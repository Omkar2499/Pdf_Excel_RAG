import os
import re
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pypdf import PdfReader
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="Document Query API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path(tempfile.gettempdir()) / "document_query_app"
DATA_DIR.mkdir(parents=True, exist_ok=True)
documents: dict[str, dict] = {}


class QueryRequest(BaseModel):
    document_id: str
    question: Optional[str] = None
    sql: Optional[str] = None


def get_gemini_client() -> OpenAI:
    api_key = os.getenv("GEMINI_API_KEY")
   
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured")
    base_url = os.getenv(
        "GEMINI_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    return OpenAI(api_key=api_key, base_url=base_url)


def gemini_text(prompt: str) -> str:
    client = get_gemini_client()
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    return response.choices[0].message.content or ""


def safe_table_name(name: str) -> str:
    name = re.sub(r"[^0-9A-Za-z_]", "_", name).strip("_")
    if not name:
        name = "sheet"
    if name[0].isdigit():
        name = "t_" + name
    return name


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/upload/pdf")
async def upload_pdf(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file")

    document_id = str(uuid.uuid4())
    path = DATA_DIR / f"{document_id}.pdf"
    path.write_bytes(await file.read())
    try:
        reader = PdfReader(str(path))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc

    documents[document_id] = {"kind": "pdf", "filename": file.filename, "text": text}
    return {"document_id": document_id, "filename": file.filename, "pages": len(reader.pages)}


@app.post("/upload/excel")
async def upload_excel(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Please upload an Excel file")

    document_id = str(uuid.uuid4())
    suffix = ".xls" if (file.filename or "").lower().endswith(".xls") else ".xlsx"
    path = DATA_DIR / f"{document_id}{suffix}"
    path.write_bytes(await file.read())
    try:
        excel = pd.ExcelFile(path)
        db_path = DATA_DIR / f"{document_id}.sqlite"
        with sqlite3.connect(db_path) as connection:
            table_names = []
            for sheet in excel.sheet_names:
                table = safe_table_name(sheet)
                original = table
                suffix = 2
                while table.lower() in [name.lower() for name in table_names]:
                    table = f"{original}_{suffix}"
                    suffix += 1
                frame = pd.read_excel(path, sheet_name=sheet)
                columns = [safe_table_name(str(column)) for column in frame.columns]
                unique_columns = []
                for column in columns:
                    candidate = column
                    index = 2
                    while candidate.lower() in [name.lower() for name in unique_columns]:
                        candidate = f"{column}_{index}"
                        index += 1
                    unique_columns.append(candidate)
                frame.columns = unique_columns
                frame.to_sql(table, connection, index=False, if_exists="replace")
                table_names.append(table)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read Excel file: {exc}") from exc

    documents[document_id] = {
        "kind": "excel",
        "filename": file.filename,
        "db_path": str(db_path),
        "tables": table_names,
    }
    return {"document_id": document_id, "filename": file.filename, "tables": table_names}


def describe_excel_schema(db_path: str) -> str:
    with sqlite3.connect(db_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        parts = []
        for (table,) in tables:
            columns = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            column_text = ", ".join(f"{row[1]} ({row[2]})" for row in columns)
            parts.append(f'{table}({column_text})')
        return "\n".join(parts)


def extract_sql(text: str) -> str:
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip().rstrip(";")
    lines = [line for line in text.strip().splitlines() if not line.lower().startswith("sql")]
    return "\n".join(lines).strip().rstrip(";")


def execute_read_only(db_path: str, sql: str):
    if not re.match(r"^\s*(SELECT|WITH)\b", sql, flags=re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Only SELECT and WITH read-only queries are allowed")
    forbidden = re.search(
        r"\b(INSERT|UPDATE|DELETE|REPLACE|CREATE|ALTER|DROP|ATTACH|DETACH|VACUUM|REINDEX)\b",
        sql,
        flags=re.IGNORECASE,
    )
    if forbidden:
        raise HTTPException(status_code=400, detail="Write and schema-changing statements are not allowed")
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.execute(sql)
        rows = [dict(row) for row in cursor.fetchall()]
        columns = [description[0] for description in cursor.description or []]
    return columns, rows


@app.post("/query/pdf")
def query_pdf(request: QueryRequest):
    document = documents.get(request.document_id)
    if not document or document["kind"] != "pdf":
        raise HTTPException(status_code=404, detail="PDF document not found")
    question = (request.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="A question is required")

    prompt = (
        "Answer the question using only the supplied document. "
        "If the document does not contain the answer, say so clearly.\n\n"
        f"DOCUMENT:\n{document['text'][:120000]}\n\nQUESTION:\n{question}"
    )
    return {"answer": gemini_text(prompt)}


@app.post("/query/excel")
def query_excel(request: QueryRequest):
    document = documents.get(request.document_id)
    if not document or document["kind"] != "excel":
        raise HTTPException(status_code=404, detail="Excel document not found")

    sql = (request.sql or "").strip()
    if not sql:
        question = (request.question or "").strip()
        if not question:
            raise HTTPException(status_code=400, detail="A question or SQL query is required")
        schema = describe_excel_schema(document["db_path"])
        prompt = (
            "Convert the user's question to one SQLite read-only SELECT or WITH query. "
            "Return only SQL in a fenced sql block. Use only these tables and columns.\n\n"
            f"SCHEMA:\n{schema}\n\nQUESTION:\n{question}"
        )
        sql = extract_sql(gemini_text(prompt))

    columns, rows = execute_read_only(document["db_path"], sql)
    return {"sql": sql, "columns": columns, "rows": rows}


@app.post("/query/excel/explain")
def explain_excel(request: QueryRequest):
    result = query_excel(request)
    prompt = (
        "Explain this SQL result briefly in plain language. "
        f"Question: {request.question or 'Execute query'}\n"
        f"SQL: {result['sql']}\n"
        f"Columns: {result['columns']}\n"
        f"Rows (maximum 100 shown): {result['rows'][:100]}"
    )
    return {**result, "explanation": gemini_text(prompt)}
