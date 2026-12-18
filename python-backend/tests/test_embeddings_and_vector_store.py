from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.schemas.documents import ChunkMetadata, DocumentChunk
from app.schemas.vector_store import SearchResult
from app.services.embedding_service import EmbeddingsService
from app.services.reranker_service import RerankerService
from app.services.sparse_encoder import build_sparse_vector, tokenize_legal_terms
from app.services.vector_service import VectorStoreService, merge_overlapping_texts


@pytest.mark.asyncio
async def test_embeddings_service_caches_sha256_vectors(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_vector = [0.1] * 768
    call_count = 0

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"embedding": fake_vector}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, json):
            nonlocal call_count
            call_count += 1
            return FakeResponse()

    monkeypatch.setattr("app.services.embedding_service.httpx.AsyncClient", FakeAsyncClient)

    service = EmbeddingsService(Settings())
    v1 = await service.generate_embedding("contract consideration")
    v2 = await service.generate_embedding("contract consideration")

    assert v1 == fake_vector
    assert v2 == fake_vector
    assert call_count == 1
    stats = service.get_cache_stats()
    assert stats.size == 1
    assert stats.hits == 1
    assert stats.misses == 1
    assert stats.hitRatePercent == 50.0

    service.clear_cache()
    assert service.get_cache_stats().size == 0


@pytest.mark.asyncio
async def test_vector_store_upsert_and_deduplicated_search() -> None:
    service = VectorStoreService(Settings())
    mock_client = MagicMock()
    mock_client.get_collections = AsyncMock(return_value=SimpleNamespace(collections=[]))
    mock_client.create_collection = AsyncMock()
    mock_client.upsert = AsyncMock()
    mock_client.query_points = AsyncMock(
        return_value=SimpleNamespace(
            points=[
                SimpleNamespace(
                    id="1",
                    score=0.92,
                    payload={
                        "chunkId": "c1",
                        "documentId": "d1",
                        "filename": "a.pdf",
                        "text": "Identical legal clause text for testing deduplication.",
                        "chunkIndex": 0,
                        "totalChunks": 2,
                    },
                ),
                SimpleNamespace(
                    id="2",
                    score=0.91,
                    payload={
                        "chunkId": "c2",
                        "documentId": "d2",
                        "filename": "b.pdf",
                        "text": "Identical legal clause text for testing deduplication.",
                        "chunkIndex": 0,
                        "totalChunks": 2,
                    },
                ),
                SimpleNamespace(
                    id="3",
                    score=0.85,
                    payload={
                        "chunkId": "c3",
                        "documentId": "d1",
                        "filename": "a.pdf",
                        "text": "Distinct second clause regarding indemnification.",
                        "chunkIndex": 1,
                        "totalChunks": 2,
                    },
                ),
            ]
        )
    )
    mock_client.delete = AsyncMock()
    service._client = mock_client

    await service.ensure_collection_exists()
    mock_client.create_collection.assert_awaited_once()

    chunk = DocumentChunk(
        id="00000000-0000-0000-0000-000000000001",
        documentId="d1",
        chunkIndex=0,
        content="Clause text",
        characterCount=11,
        metadata=ChunkMetadata(
            documentId="d1",
            originalName="a.pdf",
            chunkIndex=0,
            totalChunks=1,
        ),
    )
    ok = await service.upsert_chunks([chunk], [[0.0] * 768])
    assert ok is True
    mock_client.upsert.assert_awaited_once()

    results = await service.search_similar([0.0] * 768, limit=4)
    assert len(results) == 2
    assert results[0].chunkId == "c1"
    assert results[1].chunkId == "c3"

    deleted = await service.delete_document_points("d1")
    assert deleted is True
    mock_client.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_hybrid_sparse_encoder_and_qdrant_rrf_search() -> None:
    terms = tokenize_legal_terms("What does Section 3A say about training places?")
    assert "3a" in terms
    assert "section_3a" in terms

    sparse_vec = build_sparse_vector("Section 3A training places Section 3A")
    assert len(sparse_vec.indices) > 0
    assert sparse_vec.indices == sorted(sparse_vec.indices)
    assert len(sparse_vec.indices) == len(set(sparse_vec.indices))

    service = VectorStoreService(Settings())
    mock_client = MagicMock()
    mock_client.get_collections = AsyncMock(return_value=SimpleNamespace(collections=[]))
    mock_client.create_collection = AsyncMock()
    mock_client.upsert = AsyncMock()
    mock_client.query_points = AsyncMock(
        return_value=SimpleNamespace(
            points=[
                SimpleNamespace(
                    id="c1",
                    score=0.5,
                    payload={
                        "chunkId": "c1",
                        "documentId": "d1",
                        "filename": "labour.pdf",
                        "text": "Section 3A: Training places reserved by employers.",
                        "chunkIndex": 0,
                        "totalChunks": 1,
                        "pageNumber": 31,
                        "sectionHeading": "Section 3A",
                    },
                )
            ]
        )
    )
    service._client = mock_client

    await service.ensure_collection_exists()
    assert service.supports_hybrid is True
    create_kwargs = mock_client.create_collection.call_args.kwargs
    assert "dense" in create_kwargs["vectors_config"]
    assert "sparse" in create_kwargs["sparse_vectors_config"]

    chunk = DocumentChunk(
        id="00000000-0000-0000-0000-000000000002",
        documentId="d1",
        chunkIndex=0,
        content="Section 3A: Training places reserved by employers.",
        characterCount=50,
        metadata=ChunkMetadata(
            documentId="d1",
            originalName="labour.pdf",
            chunkIndex=0,
            totalChunks=1,
            pageNumber=31,
            sectionHeading="Section 3A",
        ),
    )
    await service.upsert_chunks([chunk], [[0.1] * 768])
    upsert_points = mock_client.upsert.call_args.kwargs["points"]
    assert isinstance(upsert_points[0].vector, dict)
    assert "dense" in upsert_points[0].vector
    assert "sparse" in upsert_points[0].vector

    results = await service.search_similar(
        [0.1] * 768,
        limit=10,
        query_text="What does Section 3A say?",
    )
    assert len(results) == 1
    query_kwargs = mock_client.query_points.call_args.kwargs
    assert len(query_kwargs["prefetch"]) == 2
    assert query_kwargs["query"].fusion.value == "rrf"


@pytest.mark.asyncio
async def test_reranker_boosts_exact_legal_match_and_filters_noise() -> None:
    reranker = RerankerService(Settings(RAG_MIN_SCORE=0.25, RERANKER_USE_CROSS_ENCODER=False))
    candidates = [
        SearchResult(
            chunkId="c-noise",
            documentId="d1",
            filename="unrelated.pdf",
            text="Recipes for sourdough bread require flour and water.",
            chunkIndex=0,
            totalChunks=1,
            score=0.42,
        ),
        SearchResult(
            chunkId="c-generic",
            documentId="d1",
            filename="labour.pdf",
            text="Training obligations for employers apply across general trades.",
            chunkIndex=1,
            totalChunks=5,
            score=0.78,
        ),
        SearchResult(
            chunkId="c-exact",
            documentId="d1",
            filename="labour.pdf",
            text="Training places shall be reserved by employers under apprenticeship contracts.",
            chunkIndex=2,
            totalChunks=5,
            score=0.70,
            pageNumber=31,
            sectionHeading="Section 3A",
        ),
    ]

    ranked = await reranker.rerank(
        "What does Section 3A say about training places?",
        candidates,
        top_k=4,
        min_score=0.25,
        hybrid_mode=True,
    )

    chunk_ids = [r.chunkId for r in ranked]
    assert "c-noise" not in chunk_ids
    assert ranked[0].chunkId == "c-exact"
    assert ranked[0].score > ranked[1].score


@pytest.mark.asyncio
async def test_expand_context_window_merges_neighbors_without_duplicate_overlap() -> None:
    overlap_a = "employer shall register the contract "
    overlap_b = "within three months of signing."
    chunk_0_text = f"Clause 1 preamble: {overlap_a}"
    chunk_1_text = f"{overlap_a}with the Apprenticeship Adviser {overlap_b}"
    chunk_2_text = f"{overlap_b} Provided that delay may be condoned."

    assert merge_overlapping_texts(chunk_0_text, chunk_1_text) == (
        "Clause 1 preamble: employer shall register the contract with the Apprenticeship Adviser within three months of signing."
    )

    service = VectorStoreService(Settings(CONTEXT_EXPANSION_WINDOW=1))
    mock_client = MagicMock()
    mock_client.scroll = AsyncMock(
        return_value=(
            [
                SimpleNamespace(payload={"chunkIndex": 0, "text": chunk_0_text}),
                SimpleNamespace(payload={"chunkIndex": 2, "text": chunk_2_text}),
            ],
            None,
        )
    )
    service._client = mock_client

    hit = SearchResult(
        chunkId="c1",
        documentId="doc-1",
        filename="labour.pdf",
        text=chunk_1_text,
        chunkIndex=1,
        totalChunks=3,
        score=0.91,
        pageNumber=31,
        sectionHeading="Rule 6",
    )

    expanded = await service.expand_context_window([hit], window=1)
    assert len(expanded) == 1
    assert expanded[0].text == chunk_1_text
    assert expanded[0].expandedText is not None
    assert "Clause 1 preamble" in expanded[0].expandedText
    assert "Provided that delay may be condoned." in expanded[0].expandedText
    assert expanded[0].expandedText.count(overlap_a.strip()) == 1
    assert expanded[0].expandedText.count(overlap_b.strip()) == 1
