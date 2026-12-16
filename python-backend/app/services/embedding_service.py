import asyncio
import hashlib
import logging
import time

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings, get_settings
from app.schemas.embeddings import CacheStats

logger = logging.getLogger(__name__)


class EmbeddingsService:
    """Generates Ollama embeddings with an in-memory SHA-256 content cache."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._cache: dict[str, list[float]] = {}
        self._cache_hits = 0
        self._cache_misses = 0

    @property
    def model_name(self) -> str:
        return self._settings.resolved_embedding_model

    async def generate_embedding(self, text: str) -> list[float]:
        hash_key = hashlib.sha256(text.encode("utf-8")).hexdigest()

        if hash_key in self._cache:
            self._cache_hits += 1
            total = self._cache_hits + self._cache_misses
            hit_rate = (self._cache_hits / total) * 100
            logger.info(
                f"[cache-hit] SHA256:{hash_key[:8]} (0ms latency | hit rate: {hit_rate:.1f}%)"
            )
            return self._cache[hash_key]

        start_time = time.perf_counter()
        logger.info(
            f"[cache-miss] generating vector via {self.model_name} (text length: {len(text)} chars)"
        )

        url = f"{self._settings.ollama_base_url}/api/embeddings"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    url,
                    json={"model": self.model_name, "prompt": text},
                )
        except Exception as exc:
            logger.error(f"Ollama embedding service unreachable: {exc}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not reach Ollama embedding model.",
            ) from exc

        if response.status_code >= 400:
            logger.error(
                f"Ollama embedding error status {response.status_code}: {response.text}"
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Ollama returned an error generating embeddings.",
            )

        data = response.json()
        embedding = data.get("embedding")
        if not isinstance(embedding, list):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Invalid response format received from Ollama embedding service.",
            )

        latency_ms = round((time.perf_counter() - start_time) * 1000)
        self._cache_misses += 1
        self._cache[hash_key] = embedding
        logger.info(
            f"[cache-store] cached {len(embedding)}D vector for SHA256:{hash_key[:8]} ({latency_ms}ms)"
        )
        return embedding

    async def generate_batch_embeddings(
        self, texts: list[str], concurrency: int | None = None
    ) -> list[list[float]]:
        limit = concurrency or self._settings.embedding_batch_concurrency
        logger.info(
            f"[embedding-batch] processing {len(texts)} chunks with concurrency limit {limit}"
        )
        if not texts:
            return []

        semaphore = asyncio.Semaphore(max(1, limit))
        results: list[list[float] | None] = [None] * len(texts)

        async def _process(index: int, item: str) -> None:
            async with semaphore:
                results[index] = await self.generate_embedding(item)
                if (index + 1) % 50 == 0 or index == len(texts) - 1:
                    logger.info(
                        f"[embedding-batch] progress: {index + 1}/{len(texts)} vectors generated"
                    )

        await asyncio.gather(*(_process(i, t) for i, t in enumerate(texts)))
        return [vec for vec in results if vec is not None]

    def get_cache_stats(self) -> CacheStats:
        total = self._cache_hits + self._cache_misses
        hit_rate_percent = (
            round((self._cache_hits / total) * 100, 1) if total > 0 else 0.0
        )
        estimated_memory_kb = (len(self._cache) * self._settings.vector_dimensions * 4) / 1024
        return CacheStats(
            size=len(self._cache),
            hits=self._cache_hits,
            misses=self._cache_misses,
            hitRatePercent=hit_rate_percent,
            estimatedMemorySaved=f"{estimated_memory_kb:.1f} KB",
        )

    def clear_cache(self) -> None:
        prev_size = len(self._cache)
        self._cache.clear()
        logger.info(f"[cache-cleared] purged {prev_size} cached embedding vectors")
