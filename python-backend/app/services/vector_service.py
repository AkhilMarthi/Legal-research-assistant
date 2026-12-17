import logging
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.core.config import Settings, get_settings
from app.schemas.documents import DocumentChunk
from app.schemas.vector_store import SearchResult, VectorStoreInfoResponse

logger = logging.getLogger(__name__)


class VectorStoreService:
    """Manages Qdrant collection initialization, vector upserts, search, and deletions."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._qdrant_url = self._settings.resolved_qdrant_url
        self._collection_name = self._settings.qdrant_collection
        self._vector_dimensions = self._settings.vector_dimensions
        self._client = AsyncQdrantClient(url=self._qdrant_url)

    async def ensure_collection_exists(self) -> None:
        try:
            collections = await self._client.get_collections()
            exists = any(c.name == self._collection_name for c in collections.collections)
            if not exists:
                logger.info(
                    f'Collection "{self._collection_name}" not found. Creating with vectorSize={self._vector_dimensions}, distance=Cosine...'
                )
                await self._client.create_collection(
                    collection_name=self._collection_name,
                    vectors_config=VectorParams(
                        size=self._vector_dimensions,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info(f'Collection "{self._collection_name}" created successfully!')
            else:
                logger.info(f'Collection "{self._collection_name}" already exists.')
        except Exception as exc:
            logger.error(f"Failed to reach Qdrant at {self._qdrant_url}: {exc}")

    async def close(self) -> None:
        await self._client.close()

    async def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> bool:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Mismatch between chunk count ({len(chunks)}) and embedding count ({len(embeddings)})."
            )

        logger.info(
            f'[qdrant-upsert] preparing {len(chunks)} points for collection "{self._collection_name}"'
        )

        points = [
            PointStruct(
                id=chunk.id,
                vector=embeddings[idx],
                payload={
                    "chunkId": chunk.id,
                    "documentId": chunk.documentId,
                    "filename": chunk.metadata.originalName,
                    "text": chunk.content,
                    "chunkIndex": chunk.chunkIndex,
                    "totalChunks": chunk.metadata.totalChunks,
                    "characterCount": chunk.characterCount,
                    "pageNumber": chunk.metadata.pageNumber,
                    "sectionHeading": chunk.metadata.sectionHeading,
                },
            )
            for idx, chunk in enumerate(chunks)
        ]

        batch_size = 100
        total_batches = (len(points) + batch_size - 1) // batch_size if points else 0
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            await self._client.upsert(
                collection_name=self._collection_name,
                wait=True,
                points=batch,
            )
            logger.info(
                f"[qdrant-upsert] batch {i // batch_size + 1}/{total_batches} upserted ({len(batch)} points)"
            )

        logger.info(
            f'Successfully indexed {len(chunks)} chunks into Qdrant collection "{self._collection_name}"!'
        )
        return True

    async def search_similar(
        self,
        query_vector: list[float],
        limit: int = 4,
        document_id: Optional[str] = None,
    ) -> list[SearchResult]:
        logger.info(
            f"[qdrant-search] executing similarity search (limit: {limit}"
            f"{f', docFilter: {document_id}' if document_id else ''})..."
        )

        query_filter = (
            Filter(
                must=[
                    FieldCondition(
                        key="documentId",
                        match=MatchValue(value=document_id),
                    )
                ]
            )
            if document_id
            else None
        )

        response = await self._client.query_points(
            collection_name=self._collection_name,
            query=query_vector,
            limit=max(limit * 3, 12),
            query_filter=query_filter,
            with_payload=True,
        )

        unique_results: list[SearchResult] = []
        seen_texts: set[str] = set()

        for point in response.points:
            payload = point.payload or {}
            raw_text = str(payload.get("text") or "")
            text_key = raw_text.strip()[:80]
            if text_key in seen_texts:
                continue
            seen_texts.add(text_key)

            raw_page = payload.get("pageNumber")
            page_number = int(raw_page) if raw_page is not None else None
            raw_section = payload.get("sectionHeading")
            section_heading = str(raw_section) if raw_section else None

            unique_results.append(
                SearchResult(
                    chunkId=str(payload.get("chunkId") or point.id),
                    documentId=str(payload.get("documentId") or ""),
                    filename=str(payload.get("filename") or ""),
                    text=raw_text,
                    chunkIndex=int(payload.get("chunkIndex") or 0),
                    totalChunks=int(payload.get("totalChunks") or 0),
                    score=float(point.score),
                    pageNumber=page_number,
                    sectionHeading=section_heading,
                )
            )
            if len(unique_results) >= limit:
                break

        logger.info(
            f"[qdrant-search] Qdrant matched {len(response.points)} points, deduplicated to {len(unique_results)} unique chunks"
        )
        return unique_results

    async def get_collection_info(self) -> VectorStoreInfoResponse:
        try:
            info = await self._client.get_collection(self._collection_name)
            status_str = (
                info.status.value if hasattr(info.status, "value") else str(info.status)
            )
            return VectorStoreInfoResponse(
                success=True,
                collection=self._collection_name,
                pointsCount=info.points_count or 0,
                status=status_str,
            )
        except Exception as exc:
            return VectorStoreInfoResponse(
                success=False,
                error=str(exc) or "Could not fetch collection info from Qdrant.",
            )

    async def delete_document_points(self, document_id: str) -> bool:
        try:
            await self._client.delete(
                collection_name=self._collection_name,
                points_selector=FilterSelector(
                    filter=Filter(
                        must=[
                            FieldCondition(
                                key="documentId",
                                match=MatchValue(value=document_id),
                            )
                        ]
                    )
                ),
            )
            logger.info(
                f'Deleted vectors for documentId="{document_id}" from Qdrant.'
            )
            return True
        except Exception as exc:
            logger.error(
                f'Error deleting vectors for documentId="{document_id}": {exc}'
            )
            return False
