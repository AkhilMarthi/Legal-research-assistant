import hashlib
import logging

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings, get_settings
from app.schemas.documents import ChunkMetadata, DocumentChunk

logger = logging.getLogger(__name__)


def generate_deterministic_chunk_id(original_name: str, chunk_index: int) -> str:
    """Deterministically derives an RFC 4122-shaped UUID from filename + chunkIndex."""
    digest = hashlib.md5(
        f"{original_name}::chunk_{chunk_index}".encode("utf-8")
    ).hexdigest()
    return f"{digest[0:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"


class ChunkingService:
    """Splits extracted document text into overlapping chunks with deterministic IDs."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self._document_chunks_map: dict[str, list[DocumentChunk]] = {}
        self._text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=cfg.chunk_size,
            chunk_overlap=cfg.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    async def chunk_text(
        self,
        document_id: str,
        original_name: str,
        text: str,
    ) -> list[DocumentChunk]:
        logger.info(
            f'Chunking text for document "{original_name}" ({len(text)} characters)...'
        )
        raw_chunks = self._text_splitter.split_text(text)
        total_chunks = len(raw_chunks)

        chunks = [
            DocumentChunk(
                id=generate_deterministic_chunk_id(original_name, idx),
                documentId=document_id,
                chunkIndex=idx,
                content=content.strip(),
                characterCount=len(content),
                metadata=ChunkMetadata(
                    documentId=document_id,
                    originalName=original_name,
                    chunkIndex=idx,
                    totalChunks=total_chunks,
                ),
            )
            for idx, content in enumerate(raw_chunks)
        ]

        self._document_chunks_map[document_id] = chunks
        logger.info(
            f'Successfully generated {total_chunks} chunks for document "{original_name}"'
        )
        return chunks

    def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        return self._document_chunks_map.get(document_id, [])

    def remove_chunks(self, document_id: str) -> bool:
        return self._document_chunks_map.pop(document_id, None) is not None
