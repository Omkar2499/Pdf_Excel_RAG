import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Document Query Assistant", layout="wide")
st.title("Document Query Assistant")
st.caption("Ask Gemini questions about PDFs or query Excel sheets with SQL.")


def api_post(path: str, **kwargs):
    try:
        response = requests.post(f"{API_URL}{path}", timeout=120, **kwargs)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        detail = ""
        if exc.response is not None:
            try:
                detail = exc.response.json().get("detail", exc.response.text)
            except ValueError:
                detail = exc.response.text
        st.error(detail or str(exc))
        return None


if "document_id" not in st.session_state:
    st.session_state.document_id = None
    st.session_state.kind = None

with st.sidebar:
    st.header("Upload")
    uploaded = st.file_uploader("PDF or Excel", type=["pdf", "xlsx", "xls"])
    if uploaded and st.button("Process document"):
        suffix = uploaded.name.lower()
        endpoint = "/upload/pdf" if suffix.endswith(".pdf") else "/upload/excel"
        result = api_post(
            endpoint,
            files={"file": (uploaded.name, uploaded.getvalue())},
        )
        if result:
            st.session_state.document_id = result["document_id"]
            st.session_state.kind = "pdf" if suffix.endswith(".pdf") else "excel"
            st.success(f"Processed {uploaded.name}")

    if st.session_state.document_id:
        st.write(f"Document ID: `{st.session_state.document_id[:8]}...`")

if not st.session_state.document_id:
    st.info("Upload and process a PDF or Excel document to begin.")
    st.stop()

if st.session_state.kind == "pdf":
    question = st.text_area("Question", placeholder="What does the document say about...")
    if st.button("Ask Gemini", type="primary") and question.strip():
        result = api_post(
            "/query/pdf",
            json={"document_id": st.session_state.document_id, "question": question},
        )
        if result:
            st.subheader("Answer")
            st.write(result["answer"])
            if result.get("retrieved_chunks"):
                with st.expander("Retrieved RAG context"):
                    for index, chunk in enumerate(result["retrieved_chunks"], start=1):
                        st.markdown(
                            f"**{index}. Page {chunk['page']} "
                            f"(similarity: {chunk['score']:.4f})**"
                        )
                        st.write(chunk["text"])
else:
    mode = st.radio("Excel query mode", ["Natural language", "SQL"], horizontal=True)
    if mode == "Natural language":
        question = st.text_area("Question", placeholder="How many rows have status = completed?")
        if st.button("Generate SQL and run", type="primary") and question.strip():
            result = api_post(
                "/query/excel/explain",
                json={"document_id": st.session_state.document_id, "question": question},
            )
            if result:
                st.code(result["sql"], language="sql")
                st.dataframe(pd.DataFrame(result["rows"], columns=result["columns"]), use_container_width=True)
                st.write(result["explanation"])
    else:
        sql = st.text_area(
            "SQLite query",
            height=180,
            placeholder="SELECT * FROM table_name LIMIT 100;",
        )
        if st.button("Run SQL", type="primary") and sql.strip():
            result = api_post(
                "/query/excel",
                json={"document_id": st.session_state.document_id, "sql": sql},
            )
            if result:
                st.code(result["sql"], language="sql")
                st.dataframe(pd.DataFrame(result["rows"], columns=result["columns"]), use_container_width=True)
