from typing import Optional

from pydantic import BaseModel


class GenerateEmbeddingRequest(BaseModel):
    text: Optional[str] = None


class GenerateEmbeddingResponse(BaseModel):
    success: bool
    model: str
    dimensions: int
    sampleVector: list[float]
    fullVector: list[float]


class CacheStats(BaseModel):
    size: int
    hits: int
    misses: int
    hitRatePercent: float
    estimatedMemorySaved: str


class CacheStatsResponse(BaseModel):
    success: bool
    stats: CacheStats


class ClearCacheResponse(BaseModel):
    success: bool
    message: str
