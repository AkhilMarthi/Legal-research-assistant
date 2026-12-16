# Legal Research Assistant (Node.js & Python Backends + Shared React Frontend)

Local RAG-powered Legal Research Assistant backed by **Ollama** (`llama3.2` + `nomic-embed-text`) and **Qdrant**, with two functionally equivalent backends sharing a single **React + Vite** frontend:

```text
Legal research assistant/
├── frontend/             # Shared React + Vite frontend (port 5174)
├── nodejs-backend/       # Original NestJS / TypeScript backend (port 3000)
├── python-backend/       # Migrated FastAPI / Python backend (host port 8000 / container 3000)
├── uploads/              # Shared uploaded documents
├── docker-compose.yml    # Switch backends via Docker Compose profiles
└── .env                  # Shared environment config
```

---

## Running with Docker Compose (Recommended)

Because `frontend/vite.config.ts` proxies `/api/*` to `http://backend:3000`, `docker-compose.yml` uses Docker Compose profiles (`node` and `python`) so whichever backend is active registers the `backend` network alias on `legal-net`. **No frontend changes are needed to switch backends.**

### 1. Run with the Python (FastAPI) backend

```bash
docker compose --profile python up --build
```

- Frontend: `http://localhost:5174`
- Python Backend (direct): `http://localhost:8000`
- Qdrant Dashboard: `http://localhost:6333/dashboard`
- Ollama API: `http://localhost:11434`

### 2. Switch to the Node.js (NestJS) backend

Stop the Python backend and start the Node.js profile (sharing the same `ollama`, `qdrant`, `uploads`, and `frontend`):

```bash
docker compose stop python-backend
docker compose --profile node up -d --build
```

- Frontend: `http://localhost:5174`
- Node.js Backend (direct): `http://localhost:3000`

### 3. Switch back to Python

```bash
docker compose stop nodejs-backend
docker compose --profile python up -d
```

### Pull Ollama Models (first-time setup)

```bash
docker exec -it legal-ollama ollama pull llama3.2
docker exec -it legal-ollama ollama pull nomic-embed-text
```

---

## Running Backends Locally Outside Docker

Ensure Ollama (`localhost:11434`) and Qdrant (`localhost:6333`) are running, then start either backend:

- **Node.js**:
  ```bash
  cd nodejs-backend
  npm install
  npm run start:dev
  ```
- **Python**:
  ```bash
  cd python-backend
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  cp .env.example .env
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
  ```

---

## Node.js-to-Python Mapping

| Component / Concern | Node.js (`nodejs-backend/`) | Python (`python-backend/`) |
|---|---|---|
| Web Framework | NestJS 11 + Express | FastAPI + Uvicorn |
| Validation / DTOs | TypeScript interfaces | Pydantic v2 + FastAPI validation |
| Config | `process.env` | Pydantic Settings (`app/core/config.py`) |
| HTTP Client | Native `fetch` + `AbortController` | `httpx.AsyncClient` |
| File Upload | Multer `diskStorage` | FastAPI `UploadFile` streamed to `UPLOAD_DIR` |
| PDF Parsing | `pdf-parse` v1.1.1 | PyMuPDF (`pymupdf`) |
| Markdown / TXT | `MarkdownParser` / `TxtParser` | Exact regex & UTF-8 parity (`app/parsers/`) |
| Text Splitting | `@langchain/textsplitters` (`800`/`150`) | `langchain-text-splitters` (`800`/`150`) |
| Chunk IDs | MD5 UUID (`{originalName}::chunk_{idx}`) | Identical MD5 UUID (`chunking_service.py`) |
| Vector DB | `@qdrant/js-client-rest` (`768D`, Cosine) | `qdrant-client` `AsyncQdrantClient` (`768D`, Cosine) |
| Embedding Cache | In-memory SHA-256 `Map` + pool(5) | In-memory SHA-256 `dict` + `asyncio.Semaphore(5)` |
| Streaming | RxJS `Observable` + `@Sse()` | `StreamingResponse` (`text/event-stream`) async generator |
| Logging & Tracing | `LoggingInterceptor` (`X-Correlation-ID`) | Pure ASGI `CorrelationLoggingMiddleware` |
| Error Handling | `AllExceptionsFilter` | FastAPI exception handlers (`app/core/exceptions.py`) |
| Testing | Jest + Supertest | Pytest + `pytest-asyncio` + `httpx.ASGITransport` |

---

## Migrated Modules & Known Differences / Limitations

- **Migrated Modules**: `AppController/AppService` (`health.py`), `DocumentsModule` (`documents.py`, `document_service.py`, `chunking_service.py`, `pdf/markdown/txt_parser.py`), `EmbeddingsModule` (`embeddings.py`, `embedding_service.py`), `VectorStoreModule` (`vector_store.py`, `vector_service.py`), `ChatModule` (`chat.py`, `chat_service.py`), `MemoryModule` (`memory_service.py`), `SecurityModule` (`prompt_guard_service.py`), `Common` (`logging.py`, `exceptions.py`).
- **PDF Extraction**: PyMuPDF (`fitz`) replaces `pdf-parse` (`pdf.js`). Page count and text are preserved, though whitespace/line-wrapping may differ slightly on multi-column PDFs.
- **Session Memory Accumulation Fix**: In `nodejs-backend/src/chat/chat.service.ts`, `streamRagChat` attempts `JSON.parse()` on an already-parsed object emitted by `streamOllama`, leaving `fullAssistantReply` empty. `python-backend` properly accumulates streamed tokens so `MemoryService` persists assistant replies across turns.
- **In-Memory State**: Matching the Node.js implementation, document metadata, chunks, embedding cache, and session history are stored in-memory per process (vectors persist in Qdrant and files persist in `uploads/`).
