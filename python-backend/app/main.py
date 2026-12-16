import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import create_service_container
from app.api.routes import chat, documents, embeddings, health, vector_store
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import CorrelationLoggingMiddleware, configure_logging

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    cfg = settings or get_settings()
    container = create_service_container(cfg)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        os.makedirs(cfg.upload_dir, exist_ok=True)
        logger.info(
            f"Initializing Qdrant client at {cfg.resolved_qdrant_url}..."
        )
        await container.vector_store_service.ensure_collection_exists()
        logger.info(
            f"Python FastAPI Backend ready (LLM={cfg.ollama_llm_model}, Embed={cfg.resolved_embedding_model})"
        )
        yield
        await container.vector_store_service.close()

    app = FastAPI(
        title="Legal Research Assistant API (Python)",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.container = container

    # Pure ASGI correlation-ID + structured JSON logging middleware
    app.add_middleware(CorrelationLoggingMiddleware)

    # CORS matching NestJS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-ID"],
    )

    register_exception_handlers(app)

    # 1:1 routes matching NestJS backend (no /api prefix; Vite proxy strips /api)
    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(documents.router)
    app.include_router(embeddings.router)
    app.include_router(vector_store.router)

    return app


app = create_app()
