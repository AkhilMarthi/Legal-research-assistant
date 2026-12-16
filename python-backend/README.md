# Python Backend (FastAPI) — Legal Research Assistant

FastAPI migration of the NestJS Legal Research Assistant backend, preserving 1:1 API routes, RAG prompts, chunking parameters, Qdrant schema, SSE streaming format, and security/caching behavior.

## Local Setup

```bash
cd python-backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Run the API locally (default port `8000`, or `PORT=3000` to match NestJS):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Run tests:

```bash
pytest -v
```
