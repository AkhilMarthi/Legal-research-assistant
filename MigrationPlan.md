# Project Migration: Node.js to Python – Legal Research Assistant

Act as a **Senior Python Backend Engineer and Software Architect**.

I have an existing, completed Legal Research Assistant project built using Node.js, TypeScript, NestJS, and React.

I want to migrate the existing Node.js backend to Python while preserving the same functionality, architecture, API behavior, and AI capabilities.

**Important:** I already have basic Python knowledge. I do not need a Python tutorial or explanations of every step. Focus on migrating the existing implementation into Python.

## 1. First inspect the existing project

Before writing any code, thoroughly inspect the existing project folder.

Understand:

- Current folder structure and architecture.
- Backend modules, controllers, services, and dependencies.
- API endpoints, request/response formats, and validation.
- Document upload and processing.
- PDF, Markdown, and TXT extraction.
- Text chunking and embedding generation.
- Ollama integration and configured models.
- Qdrant collections, vector storage, and retrieval.
- RAG implementation and prompt templates.
- Streaming responses.
- Chat history and document management.
- Error handling, logging, configuration, and Docker setup.
- Frontend-to-backend communication.

Do not assume how something works. Read the actual source code.

After inspection, provide a concise migration plan and identify potential compatibility issues. Do not start coding until the inspection and migration plan are complete.

## 2. Recommended project architecture

**Keep the existing Node.js implementation intact and create a separate Python backend.**

Most importantly, maintain only ONE React frontend shared by both backends.

Use this structure:

```text
legal-research-assistant/
│
├── frontend/                   # Shared React frontend
│
├── nodejs-backend/             # Existing Node.js / NestJS backend
│
├── python-backend/             # New Python / FastAPI backend
│
├── docker-compose.yml
└── README.md
```

Requirements:

- Do not overwrite, modify, or delete the existing Node.js backend unnecessarily.
- Do not duplicate the React frontend.
- Preserve all existing frontend components, pages, styling, and application logic.
- Build the Python backend independently.
- Both backends must expose compatible APIs.
- Keep backend dependencies and configurations separate.
- Update documentation to explain how to run both implementations.
- Ensure both backends can run independently using the same frontend.

The objective is to compare Node.js and Python implementations using exactly the same frontend and user workflows.

## 3. Python technology stack

Use the following technologies where appropriate:

| Existing Technology | Python Equivalent |
|---|---|
| NestJS / Express | FastAPI |
| TypeScript interfaces / DTOs | Pydantic |
| Axios | HTTPX |
| Multer | FastAPI UploadFile |
| PDF parsing | PyMuPDF or equivalent |
| Jest | Pytest |
| Winston | Python logging |
| npm | pip or uv |
| TypeScript async/await | Python async/await |
| Environment configuration | Pydantic Settings |

For AI-related functionality:

- Ollama for local LLM inference.
- Use the same chat model as the existing project.
- Use the same embedding model.
- Qdrant for vector storage.
- LangChain Python only if it provides a clear benefit. Prefer direct implementations when practical.

Use clean, maintainable Python code with proper typing and separation of concerns.

## 4. Preserve existing functionality

The Python implementation must support everything the existing Node.js implementation currently supports.

This includes, wherever implemented:

- PDF, Markdown, and TXT uploads.
- Document extraction and processing.
- Text cleaning and chunking.
- Embedding generation.
- Vector storage in Qdrant.
- Semantic search.
- Retrieval-Augmented Generation (RAG).
- Question answering using uploaded legal documents.
- Streaming responses.
- Source citations, document references, page numbers, and sections.
- Chat history.
- Document management.
- Input validation.
- Error handling and logging.
- Prompt injection protection.
- Existing caching and other implemented functionality.

Do not remove existing features or simplify the implementation just to make migration easier.

## 5. Keep AI behavior consistent

Initially, do not redesign or optimize the AI architecture.

Keep the following consistent with the Node.js implementation:

- Ollama chat model.
- Embedding model.
- Embedding dimensions.
- Chunk size and overlap.
- Text extraction behavior.
- System prompts and prompt templates.
- Retrieval configuration.
- Top-K settings.
- Similarity thresholds.
- Qdrant collection configuration.
- Context construction.
- Citation generation.
- Streaming behavior.

Reuse the same configuration wherever possible.

If a configuration must change because of Python library differences, document the reason.

The objective is to compare language implementations, not introduce changes to AI behavior.

## 6. Python backend architecture

Use a clean and maintainable structure. For example:

```text
python-backend/
│
├── app/
│   ├── main.py
│   ├── api/
│   │   └── routes/
│   ├── core/
│   │   ├── config.py
│   │   └── logging.py
│   ├── schemas/
│   ├── services/
│   │   ├── document_service.py
│   │   ├── embedding_service.py
│   │   ├── vector_service.py
│   │   ├── retrieval_service.py
│   │   └── chat_service.py
│   ├── repositories/
│   └── utils/
│
├── tests/
├── requirements.txt
├── .env.example
├── Dockerfile
└── README.md
```

Adjust this structure based on the actual existing implementation.

Follow:

- Separation of API, business logic, and data access.
- Dependency injection where useful.
- Async operations where appropriate.
- Proper exception handling.
- Type hints.
- Environment-based configuration.
- Reusable services.
- Testable modules.

Avoid unnecessary abstractions and overengineering.

## 7. Shared frontend and API compatibility

This is a critical requirement.

The existing React frontend must be shared by both backends.

Do not create a second frontend or rewrite the existing frontend.

Both Node.js and Python backends must maintain compatible:

- API routes.
- HTTP methods.
- Request payloads.
- Response structures.
- Status codes.
- Streaming formats.
- Error response formats.
- Authentication behavior, if present.

Use an environment variable to switch between backends:

```env
# Node.js backend
VITE_API_BASE_URL=http://localhost:3000/api

# Python backend
VITE_API_BASE_URL=http://localhost:8000/api
```

The frontend should use the configured API base URL rather than hardcoded backend URLs.

Requirements:

- Preserve existing frontend components and application logic.
- Avoid frontend changes unless required for API compatibility.
- Do not duplicate API integration logic unnecessarily.
- Ensure streaming works with both backends.
- Ensure file uploads work with both backends.
- Ensure the same user workflows work against either backend.

The frontend should be runnable against either backend independently by changing configuration.

## 8. Docker and local execution

The project must continue to run locally without paid services.

Maintain:

- Ollama.
- Qdrant.
- Required persistent volumes.
- Shared React frontend.
- Existing Node.js backend.
- New Python backend.

Update Dockerfiles and Docker Compose configuration as needed.

Requirements:

- Allow the Python implementation to run independently.
- Allow the Node.js implementation to run independently.
- Allow switching the shared frontend between backends.
- Avoid unnecessary duplication of Ollama and Qdrant containers.
- Preserve existing local data where possible.
- Do not introduce AWS services, paid APIs, or cloud dependencies.

Document the commands required to start each implementation.

## 9. Migration and verification

Perform the migration in this order:

1. Inspect the existing Node.js project.
2. Document the current architecture and functionality.
3. Identify Node.js-to-Python technology mappings.
4. Propose the Python folder structure.
5. Set up the Python environment and dependencies.
6. Migrate API endpoints and business logic.
7. Migrate document processing and ingestion.
8. Migrate embeddings and Qdrant integration.
9. Migrate RAG and chat functionality.
10. Implement streaming and history.
11. Ensure compatibility with the shared React frontend.
12. Update Docker configuration.
13. Add and execute automated tests.
14. Update documentation.

Verify:

- Document uploads work.
- PDF, Markdown, and TXT extraction work.
- Embeddings are generated correctly.
- Vectors are stored and retrieved from Qdrant.
- RAG answers are generated correctly.
- Citations are preserved.
- Streaming works.
- Chat history works.
- Existing API contracts are compatible.
- The shared frontend works with both backends.
- Error handling works.
- Both backends can run independently.

Do not claim that something is tested or working unless you actually execute and verify it.

## 10. Working instructions

- Work directly with the existing project files.
- Do not generate an entirely new application without inspecting the existing one.
- Do not dump the entire codebase into the chat.
- Migrate module by module.
- Preserve the Node.js source code.
- Do not duplicate the frontend.
- Do not add unnecessary features.
- Do not change the AI architecture unnecessarily.
- Avoid lengthy explanations of basic Python concepts.
- Provide concise explanations of important implementation decisions.
- If something is unclear in the existing implementation, inspect the relevant code before making assumptions.
- If a dependency or library behaves differently in Python, handle the difference properly.
- Keep the implementation production-quality and maintainable.

## 11. Expected deliverables

At the end, I expect:

1. A complete working Python backend.
2. Existing React frontend shared by both backends.
3. Existing Node.js implementation preserved.
4. Local Ollama and Qdrant integration.
5. Docker configuration supporting both implementations.
6. Python dependencies and `.env.example`.
7. Automated tests.
8. Updated README with setup and execution instructions.
9. A concise Node.js-to-Python mapping document.
10. A summary of migrated modules and known limitations.
11. Instructions for switching the frontend between Node.js and Python.

## 12. Definition of success

The Python version should behave like the existing Node.js version.

For example:

- Open the same React frontend.
- Run it against the Node.js backend.
- Upload a legal document and ask questions.
- Switch the frontend configuration to the Python backend.
- Upload the same document and ask the same questions.
- Retrieve equivalent document sections.
- Generate answers with equivalent citations.
- Verify streaming and chat history functionality.

Both implementations should be functionally equivalent, even though their backend languages and libraries differ.

**Start by inspecting the existing project folder. Do not start implementing until you understand the existing application and have presented the migration plan.**