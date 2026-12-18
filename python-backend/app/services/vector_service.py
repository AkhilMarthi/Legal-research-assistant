import logging
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    Fusion,
    FusionQuery,
    MatchAny,
    MatchValue,
    Modifier,
    PointStruct,
    Prefetch,
    SparseVectorParams,
    VectorParams,
)

from app.core.config import Settings, get_settings
from app.schemas.documents import DocumentChunk
from app.schemas.vector_store import SearchResult, VectorStoreInfoResponse
from app.services.sparse_encoder import build_sparse_vector

logger = logging.getLogger(__name__)


def merge_overlapping_texts(left: str, right: str) -> str:
    """Stitches adjacent chunks while removing overlapping boundary characters."""
    a = left.strip()
    b = right.strip()
    if not a:
        return b
    if not b:
        return a
    if b in a:
        return a
    if a in b:
        return b

    max_overlap = min(len(a), len(b), 300)
    for overlap_len in range(max_overlap, 15, -1):
        if a[-overlap_len:] == b[:overlap_len]:
            return f"{a}{b[overlap_len:]}"

    return f"{a}\n{b}"


class VectorStoreService:
    """Manages Qdrant collection initialization, hybrid (dense + sparse BM25) upserts, search, and deletions."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._qdrant_url = self._settings.resolved_qdrant_url
        self._collection_name = self._settings.qdrant_collection
        self._vector_dimensions = self._settings.vector_dimensions
        self._supports_hybrid = self._settings.enable_hybrid_search
        self._client = AsyncQdrantClient(url=self._qdrant_url)

    @property
    def supports_hybrid(self) -> bool:
        return self._supports_hybrid

    async def ensure_collection_exists(self) -> None:
        try:
            collections = await self._client.get_collections()
            exists = any(c.name == self._collection_name for c in collections.collections)
            if not exists:
                if self._settings.enable_hybrid_search:
                    logger.info(
                        f'Collection "{self._collection_name}" not found. Creating HYBRID collection (dense={self._vector_dimensions}D Cosine + sparse BM25 IDF)...'
                    )
                    await self._client.create_collection(
                        collection_name=self._collection_name,
                        vectors_config={
                            "dense": VectorParams(
                                size=self._vector_dimensions,
                                distance=Distance.COSINE,
                            )
                        },
                        sparse_vectors_config={
                            "sparse": SparseVectorParams(modifier=Modifier.IDF)
                        },
                    )
                    self._supports_hybrid = True
                else:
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
                    self._supports_hybrid = False
                logger.info(f'Collection "{self._collection_name}" created successfully!')
            else:
                info = await self._client.get_collection(self._collection_name)
                params = getattr(getattr(info, "config", None), "params", None)
                vectors_cfg = getattr(params, "vectors", None)
                sparse_cfg = getattr(params, "sparse_vectors", None)
                has_named_dense = isinstance(vectors_cfg, dict) and "dense" in vectors_cfg
                has_sparse = isinstance(sparse_cfg, dict) and "sparse" in sparse_cfg
                self._supports_hybrid = bool(
                    self._settings.enable_hybrid_search and has_named_dense and has_sparse
                )
                mode = "hybrid (dense + sparse)" if self._supports_hybrid else "legacy dense-only"
                logger.info(
                    f'Collection "{self._collection_name}" already exists (mode={mode}).'
                )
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
            f'[qdrant-upsert] preparing {len(chunks)} points for collection "{self._collection_name}" (hybrid={self._supports_hybrid})'
        )

        points = []
        for idx, chunk in enumerate(chunks):
            if self._supports_hybrid:
                sparse_input = (
                    f"{chunk.metadata.sectionHeading} {chunk.content}"
                    if chunk.metadata.sectionHeading
                    else chunk.content
                )
                vector_value: dict[str, object] | list[float] = {
                    "dense": embeddings[idx],
                    "sparse": build_sparse_vector(sparse_input),
                }
            else:
                vector_value = embeddings[idx]

            points.append(
                PointStruct(
                    id=chunk.id,
                    vector=vector_value,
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
            )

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
        query_text: Optional[str] = None,
    ) -> list[SearchResult]:
        use_hybrid = bool(self._supports_hybrid and query_text and query_text.strip())
        candidate_limit = max(limit * 3, self._settings.rag_candidate_k)

        logger.info(
            f"[qdrant-search] executing {'hybrid RRF' if use_hybrid else 'dense'} search "
            f"(limit: {limit}, candidates: {candidate_limit}"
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

        if use_hybrid and query_text:
            sparse_query = build_sparse_vector(query_text)
            if sparse_query.indices:
                response = await self._client.query_points(
                    collection_name=self._collection_name,
                    prefetch=[
                        Prefetch(
                            query=query_vector,
                            using="dense",
                            limit=candidate_limit,
                            filter=query_filter,
                        ),
                        Prefetch(
                            query=sparse_query,
                            using="sparse",
                            limit=candidate_limit,
                            filter=query_filter,
                        ),
                    ],
                    query=FusionQuery(fusion=Fusion.RRF),
                    limit=candidate_limit,
                    with_payload=True,
                )
            else:
                response = await self._client.query_points(
                    collection_name=self._collection_name,
                    query=query_vector,
                    using="dense",
                    limit=candidate_limit,
                    query_filter=query_filter,
                    with_payload=True,
                )
        elif self._supports_hybrid:
            response = await self._client.query_points(
                collection_name=self._collection_name,
                query=query_vector,
                using="dense",
                limit=candidate_limit,
                query_filter=query_filter,
                with_payload=True,
            )
        else:
            response = await self._client.query_points(
                collection_name=self._collection_name,
                query=query_vector,
                limit=candidate_limit,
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

    async def expand_context_window(
        self,
        results: list[SearchResult],
        window: Optional[int] = None,
    ) -> list[SearchResult]:
        """Fetches adjacent chunks (N-1, N+1) per hit and merges overlapping boundaries cleanly."""
        win = self._settings.context_expansion_window if window is None else max(0, window)
        if not results or win <= 0:
            return results

        needed_by_doc: dict[str, set[int]] = {}
        for res in results:
            if not res.documentId:
                continue
            indices = needed_by_doc.setdefault(res.documentId, set())
            for offset in range(-win, win + 1):
                if offset == 0:
                    continue
                target_idx = res.chunkIndex + offset
                if target_idx < 0:
                    continue
                if res.totalChunks and target_idx >= res.totalChunks:
                    continue
                indices.add(target_idx)

        if not needed_by_doc:
            return results

        neighbor_texts: dict[tuple[str, int], str] = {}
        for res in results:
            if res.documentId:
                neighbor_texts[(res.documentId, res.chunkIndex)] = res.text

        for doc_id, indices in needed_by_doc.items():
            missing = [idx for idx in indices if (doc_id, idx) not in neighbor_texts]
            if not missing:
                continue
            try:
                records, _ = await self._client.scroll(
                    collection_name=self._collection_name,
                    scroll_filter=Filter(
                        must=[
                            FieldCondition(
                                key="documentId",
                                match=MatchValue(value=doc_id),
                            ),
                            FieldCondition(
                                key="chunkIndex",
                                match=MatchAny(any=missing),
                            ),
                        ]
                    ),
                    limit=len(missing),
                    with_payload=True,
                )
            except Exception as exc:
                logger.debug(
                    f'[context-expand] skipped neighbor fetch for documentId="{doc_id}": {exc}'
                )
                continue

            if not isinstance(records, list):
                continue

            for rec in records:
                payload = getattr(rec, "payload", None) or {}
                raw_idx = payload.get("chunkIndex")
                raw_text = str(payload.get("text") or "").strip()
                if raw_idx is not None and raw_text:
                    neighbor_texts[(doc_id, int(raw_idx))] = raw_text

        expanded_results: list[SearchResult] = []
        for res in results:
            stitched = res.text
            if res.documentId:
                ordered_indices = sorted(
                    idx
                    for idx in range(
                        max(0, res.chunkIndex - win), res.chunkIndex + win + 1
                    )
                    if (res.documentId, idx) in neighbor_texts
                )
                if len(ordered_indices) > 1:
                    stitched = ""
                    for idx in ordered_indices:
                        stitched = merge_overlapping_texts(
                            stitched, neighbor_texts[(res.documentId, idx)]
                        )
            expanded_results.append(
                res.model_copy(update={"expandedText": stitched})
            )

        logger.info(
            f"[context-expand] expanded {len(expanded_results)} chunks (window=±{win}, neighbors_loaded={len(neighbor_texts)})"
        )
        return expanded_results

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
