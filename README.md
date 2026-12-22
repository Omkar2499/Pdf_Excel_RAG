# Document Query Assistant

A Streamlit application backed by FastAPI for querying PDF and Excel documents.

- PDF documents use a RAG-style pipeline: text chunking, Gemini embeddings, vector similarity retrieval, and answer generation.
- PDF chunks and embeddings are currently kept in process memory and temporary JSON/NumPy files; this project does not currently use a vector database.
- Excel workbooks are loaded into temporary SQLite tables.
- Users can enter read-only SQLite SQL directly or describe a question in natural language.
- Gemini can translate natural-language questions into SQLite SQL and explain query results.

The Gemini integration uses Google's OpenAI-compatible API endpoint.

## Features

### PDF

- Upload a `.pdf` file.
- Extract text from PDF pages.
- Split text into overlapping chunks and generate Gemini embeddings.
- Embed the question and retrieve the most relevant chunks.
- Send retrieved chunks and page references to Gemini for a grounded answer.
- Receive an answer in the Streamlit interface.

### Excel

- Upload `.xlsx` or `.xls` workbooks.
- Import each worksheet as a SQLite table.
- Browse query results in Streamlit.
- Run direct, read-only SQLite queries.
- Ask Gemini to generate SQLite SQL from a natural-language question.
- Ask Gemini to explain the SQL and result set in plain language.

Direct SQL execution is restricted to `SELECT` and `WITH` statements. Write and schema-changing statements are rejected.

## Technology

- **Frontend:** Streamlit
- **Backend:** FastAPI
- **Data:** pandas, openpyxl, xlrd, SQLite
- **PDF parsing:** pypdf
- **AI:** Gemini through Google's OpenAI-compatible API
- **RAG retrieval:** NumPy cosine similarity over embeddings held in process memory
- **Temporary PDF RAG files:** chunk JSON and compressed NumPy embedding files
- **Excel database:** SQLite temporary databases
- **HTTP client:** OpenAI Python SDK

## Data and storage

The application uses several different storage locations.

### PDF RAG

PDF RAG does not use a traditional vector database such as FAISS, Chroma, Pinecone, or Qdrant. The backend currently:

1. Extracts text and creates chunks.
2. Requests embeddings from Gemini.
3. Keeps the chunks and NumPy embeddings in the process-local `documents` dictionary.
4. Writes chunk JSON and compressed embedding `.npz` files under the system temporary directory.
5. Computes cosine similarity using NumPy to retrieve the top matching chunks.

PDF RAG files are temporary and restart/process-bound in practice. The `.json` and `.npz` files are written for temporary persistence, but the query path primarily relies on the data loaded in memory. Restarting the FastAPI process can make its process-local `documents` entries unavailable unless the application is changed to reload this data.

### Excel

Excel sheets are loaded into temporary SQLite databases under the system temporary directory. SQLite is the database used for direct SQL and natural-language-to-SQL Excel queries.

### Session metadata

The `documents` dictionary in [backend/main.py](/D:/Git_Upload_Rag/backend/main.py) holds document metadata for the running FastAPI process. It is not a durable database and is cleared when the backend restarts.

### Gemini

Gemini is an external API used for chat completions and embeddings. It is not the application's vector or relational database.

For restart-persistent or production RAG deployment, the temporary JSON/NumPy approach should be replaced or supplemented with a managed vector database or a durable vector index plus persistent chunk metadata.

## Project structure

```text
Git_Upload_Rag/
├── backend/
│   └── main.py
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── streamlit_app.py
```

`Rag_venv/` is an optional local virtual environment and should not be committed.

The system temporary directory used by the backend can contain PDF uploads, chunk JSON, embedding `.npz` files, and Excel SQLite databases. The exact location is platform-specific.

## Prerequisites

- Windows, Linux, or macOS
- Python 3.10 or newer
- A Gemini API key
- Network access to the Gemini API
- `pip` or another Python package manager

## Installation

### 1. Open the project directory

```text
cd d:\Git_Upload_Rag
```

On Linux/macOS, use the equivalent path and directory syntax.

### 2. Create a virtual environment

Windows Command Prompt or PowerShell:

```powershell
python -m venv Rag_venv
Rag_venv\Scripts\activate
```

Windows Git Bash:

```bash
python -m venv Rag_venv
source Rag_venv/Scripts/activate
```

Linux/macOS:

```bash
python3 -m venv Rag_venv
source Rag_venv/bin/activate
```

### 3. Install dependencies

```text
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If `.xls` support is required, ensure the `xlrd` package is installed.

### 4. Configure environment variables

Copy `.env.example` to `.env`:

Windows Command Prompt:

```bat
copy .env.example .env
```

Linux/macOS or Git Bash:

```bash
cp .env.example .env
```

Edit `.env` and provide a valid key:

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
RAG_TOP_K=5
```

`GEMINI_BASE_URL` is optional because the backend has the same default value. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`, `GEMINI_EMBEDDING_MODEL` defaults to `gemini-embedding-001`, and `RAG_TOP_K` defaults to `5`.

> Never commit `.env` or paste a real API key into source code or documentation. The key should be revoked and rotated if it is exposed.

## Running the application

Start the FastAPI backend in one terminal:

```text
uvicorn backend.main:app --reload
```

The API normally runs at:

- Application: `http://localhost:8000`
- Interactive Swagger documentation: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

Start Streamlit in a second terminal from the project directory:

```text
streamlit run streamlit_app.py
```

Streamlit normally runs at `http://localhost:8501`.

If the backend is hosted elsewhere or uses another port, set:

```dotenv
API_URL=http://localhost:8000
```

`API_URL` is read by `streamlit_app.py` and defaults to `http://localhost:8000`.

## Using the application

### PDF workflow

1. Open Streamlit.
2. Upload a PDF in the sidebar.
3. Select **Process document**.
4. Enter a question.
5. Select **Ask Gemini**.

The answer is generated from the PDF chunks most similar to the question. Retrieved chunks are selected using NumPy cosine similarity against Gemini embeddings and returned with page references and scores. This is RAG-style retrieval, but the current implementation does not use an external vector database.

### Excel natural-language workflow

1. Upload an `.xlsx` or `.xls` workbook.
2. Select **Process document**.
3. Select **Natural language**.
4. Enter a question, for example:

   ```text
   How many rows have status completed?
   ```

5. Select **Generate SQL and run**.

The backend sends the workbook schema and question to Gemini, extracts the returned SQL, executes it, and requests a plain-language explanation.

### Excel direct SQL workflow

1. Process an Excel workbook.
2. Select **SQL**.
3. Enter a SQLite query, for example:

   ```sql
   SELECT * FROM Sheet1 LIMIT 100;
   ```

4. Select **Run SQL**.

Sheet and column names are normalized for SQLite. Consequently, the table names shown or returned by the API may differ from the original workbook names. Spaces and unsupported characters are converted to underscores; names beginning with digits are prefixed; duplicate normalized names receive suffixes.

## API overview

The FastAPI application provides:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Backend health check |
| `POST` | `/upload/pdf` | Upload and extract a PDF |
| `POST` | `/upload/excel` | Upload and import an Excel workbook |
| `POST` | `/query/pdf` | Ask a question about a PDF |
| `POST` | `/query/excel` | Execute SQL or generate SQL from a question |
| `POST` | `/query/excel/explain` | Execute an Excel query and explain the result |

Interactive request and response schemas are available at `/docs`.

Example health check:

```text
curl http://localhost:8000/health
```

The upload and query endpoints use in-memory document IDs. Restarting the backend may make existing IDs unavailable.

## Excel and SQL behavior

- Each workbook sheet is imported as a SQLite table.
- Duplicate or normalized table names receive suffixes.
- Duplicate or normalized column names receive suffixes.
- Direct SQL must begin with `SELECT` or `WITH`.
- Write keywords and schema-changing statements are blocked.
- SQL is executed against the temporary SQLite database associated with the uploaded workbook.
- Query results are returned as columns and rows.

Only a subset of SQLite features is appropriate for a read-only user interface. Even if the initial keyword check passes, SQL should be reviewed and additional database-level restrictions should be used before exposing this application to untrusted users.

## Security considerations

- Keep `.env` out of source control.
- Use `.gitignore` to exclude `.env`, virtual environments, and caches.
- Restrict Gemini and application network access appropriately.
- Do not expose FastAPI directly to untrusted networks without authentication.
- The current document store is process-local and in-memory.
- Uploaded PDFs, chunk JSON, embedding `.npz` files, and temporary SQLite databases should be cleaned up in production.
- Persistent vector data or a vector database should replace or supplement temporary NumPy/JSON storage for restart-persistent RAG.
- PDF text is sent to the configured Gemini model and should not be considered private unless the chosen API and account configuration meet your requirements.
- Excel SQL is designed for read-only use, but untrusted SQL should be sandboxed with stronger controls than a keyword filter.
- Natural-language SQL generation can produce invalid or unexpected SQL; Gemini output should be treated as untrusted input.

## Production notes

The default setup is intended for local development.

For deployment, consider:

- Authentication and authorization
- Persistent or distributed document storage
- File-size and page limits
- Temporary-file cleanup
- API rate limiting
- Request timeouts
- CORS restrictions instead of `allow_origins=["*"]`
- TLS and a reverse proxy
- Structured logging and monitoring
- Secrets management
- A read-only SQLite connection and stricter query validation
- Object storage instead of process-local temporary files
- Backend and frontend process supervision

## Troubleshooting

### `GEMINI_API_KEY is not configured`

Ensure `.env` exists in the project directory and contains:

```dotenv
GEMINI_API_KEY=your_api_key_here
```

Restart FastAPI after changing `.env`.

### Connection refused from Streamlit

Confirm the FastAPI process is running and reachable at `http://localhost:8000`. Set `API_URL` if FastAPI uses another address.

### Excel upload fails

- Confirm the file is `.xlsx` or `.xls`.
- For `.xls`, ensure `xlrd` is installed.
- Confirm the workbook is not corrupted or password-protected.
- Check that each sheet can be read by pandas.

### PDF upload fails

- Confirm the file is readable and valid.
- Scanned/image-only PDFs may require OCR; pypdf does not necessarily extract text from image-only pages.

### Invalid or generated SQL

Check the normalized table and column names shown by the backend or `/docs`. Natural-language SQL generation can require the user or application to clarify ambiguous table, column, or value names.

### Model not available

Model names, account access, and region support can change. Confirm `GEMINI_MODEL` is available to your API account and update it when necessary.

### Module import errors

Activate the virtual environment and reinstall dependencies:

```text
pip install -r requirements.txt
```

## Git and environment files

The repository should ignore:

- `.env`
- virtual environment directories
- Python cache and build directories

Keep `.env.example` tracked with placeholder values only.

To check whether `.env` is ignored:

```text
git check-ignore -v .env
```

If `.env` was previously tracked, removing it from Git requires an additional Git operation before pushing:

```text
git rm --cached .env
git add .gitignore
git commit -m "Ignore environment configuration"
```

Do not reuse or commit a key that was previously exposed.

## License

Add a license appropriate for your project before distributing or publishing it.
