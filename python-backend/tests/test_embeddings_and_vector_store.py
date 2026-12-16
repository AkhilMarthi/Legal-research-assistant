from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.schemas.documents import ChunkMetadata, DocumentChunk
from app.services.embedding_service import EmbeddingsService
from app.services.vector_service import VectorStoreService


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
