from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Server
    port: int = Field(default=8000, alias="PORT")
    node_env: str = Field(default="development", alias="NODE_ENV")

    # Ollama
    ollama_base_url: str = Field(default="http://ollama:11434", alias="OLLAMA_BASE_URL")
    ollama_llm_model: str = Field(default="llama3.2", alias="OLLAMA_LLM_MODEL")
    ollama_embedding_model: Optional[str] = Field(
        default=None, alias="OLLAMA_EMBEDDING_MODEL"
    )
    ollama_embed_model: str = Field(
        default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL"
    )

    # Qdrant
    qdrant_url: Optional[str] = Field(default=None, alias="QDRANT_URL")
    qdrant_host: str = Field(default="qdrant", alias="QDRANT_HOST")
    qdrant_port: int = Field(default=6333, alias="QDRANT_PORT")
    qdrant_collection: str = Field(
        default="legal_documents", alias="QDRANT_COLLECTION"
    )

    # Uploads
    upload_dir: str = Field(default="./uploads", alias="UPLOAD_DIR")
    max_file_size_mb: int = Field(default=50, alias="MAX_FILE_SIZE_MB")

    # RAG / AI constants
    vector_dimensions: int = 768
    chunk_size: int = 800
    chunk_overlap: int = 150
    rag_candidate_k: int = Field(default=20, alias="RAG_CANDIDATE_K")
    rag_top_k: int = Field(default=4, alias="RAG_TOP_K")
    rag_min_score: float = Field(default=0.25, alias="RAG_MIN_SCORE")
    enable_hybrid_search: bool = Field(default=True, alias="ENABLE_HYBRID_SEARCH")
    reranker_use_cross_encoder: bool = Field(
        default=False, alias="RERANKER_USE_CROSS_ENCODER"
    )
    reranker_cache_dir: str = Field(
        default="/tmp/flashrank_cache", alias="RERANKER_CACHE_DIR"
    )
    enable_query_rewriting: bool = Field(default=True, alias="ENABLE_QUERY_REWRITING")
    enable_context_expansion: bool = Field(
        default=True, alias="ENABLE_CONTEXT_EXPANSION"
    )
    context_expansion_window: int = Field(default=1, alias="CONTEXT_EXPANSION_WINDOW")
    max_messages_per_session: int = 10
    embedding_batch_concurrency: int = 5
    llm_temperature: float = 0.1

    @property
    def resolved_embedding_model(self) -> str:
        """Support both OLLAMA_EMBEDDING_MODEL (code) and OLLAMA_EMBED_MODEL (.env)."""
        return self.ollama_embedding_model or self.ollama_embed_model

    @property
    def resolved_qdrant_url(self) -> str:
        """Support QDRANT_URL or construct from QDRANT_HOST and QDRANT_PORT."""
        if self.qdrant_url:
            return self.qdrant_url
        return f"http://{self.qdrant_host}:{self.qdrant_port}"

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
