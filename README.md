# Document Query Assistant

Streamlit UI backed by FastAPI. PDFs are extracted and sent to Gemini with the question. Excel sheets are imported into SQLite; users can run read-only SQL directly or ask Gemini to generate SQLite SQL from a natural-language question.

## Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.

## Run

Terminal 1:
```bash
uvicorn backend.main:app --reload
```

Terminal 2:
```bash
streamlit run streamlit_app.py
```

Open the Streamlit URL (normally `http://localhost:8501`). The API docs are available at `http://localhost:8000/docs`.

## Excel behavior

- Sheet names become SQLite table names.
- Column names are normalized for SQLite.
- Natural-language questions are converted to read-only SQLite SQL.
- Direct SQL mode only permits read-only `SELECT` and `WITH` statements.
