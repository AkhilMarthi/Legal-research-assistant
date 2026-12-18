from dataclasses import dataclass

from fastapi import Request

from app.core.config import Settings, get_settings
from app.parsers.markdown_parser import MarkdownParser
from app.parsers.pdf_parser import PdfParser
from app.parsers.txt_parser import TxtParser
from app.services.chat_service import ChatService
from app.services.chunking_service import ChunkingService
from app.services.document_service import DocumentsService
from app.services.embedding_service import EmbeddingsService
from app.services.memory_service import MemoryService
from app.services.prompt_guard_service import PromptGuardService
from app.services.reranker_service import RerankerService
from app.services.vector_service import VectorStoreService


@dataclass
class ServiceContainer:
    """Holds singleton service instances for the application lifecycle."""

    settings: Settings
    prompt_guard_service: PromptGuardService
    memory_service: MemoryService
    chunking_service: ChunkingService
    embeddings_service: EmbeddingsService
    vector_store_service: VectorStoreService
    reranker_service: RerankerService
    documents_service: DocumentsService
    chat_service: ChatService


def create_service_container(settings: Settings | None = None) -> ServiceContainer:
    cfg = settings or get_settings()
    prompt_guard = PromptGuardService()
    memory = MemoryService(max_messages_per_session=cfg.max_messages_per_session)
    chunking = ChunkingService(settings=cfg)
    embeddings = EmbeddingsService(settings=cfg)
    vector_store = VectorStoreService(settings=cfg)
    reranker = RerankerService(settings=cfg)
    documents = DocumentsService(
        pdf_parser=PdfParser(),
        markdown_parser=MarkdownParser(),
        txt_parser=TxtParser(),
        chunking_service=chunking,
        embeddings_service=embeddings,
        vector_store_service=vector_store,
    )
    chat = ChatService(
        embeddings_service=embeddings,
        vector_store_service=vector_store,
        memory_service=memory,
        prompt_guard_service=prompt_guard,
        reranker_service=reranker,
        settings=cfg,
    )
    return ServiceContainer(
        settings=cfg,
        prompt_guard_service=prompt_guard,
        memory_service=memory,
        chunking_service=chunking,
        embeddings_service=embeddings,
        vector_store_service=vector_store,
        reranker_service=reranker,
        documents_service=documents,
        chat_service=chat,
    )


def get_container(request: Request) -> ServiceContainer:
    return request.app.state.container
