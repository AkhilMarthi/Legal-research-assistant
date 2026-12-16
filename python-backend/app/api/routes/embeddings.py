from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import ServiceContainer, get_container
from app.schemas.embeddings import (
    CacheStatsResponse,
    ClearCacheResponse,
    GenerateEmbeddingRequest,
    GenerateEmbeddingResponse,
)

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


@router.post("/generate", response_model=GenerateEmbeddingResponse)
async def generate(
    body: GenerateEmbeddingRequest,
    container: ServiceContainer = Depends(get_container),
) -> GenerateEmbeddingResponse:
    if not body.text or not isinstance(body.text, str) or len(body.text.strip()) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Field "text" is required and cannot be empty.',
        )

    vector = await container.embeddings_service.generate_embedding(body.text.strip())
    return GenerateEmbeddingResponse(
        success=True,
        model=container.embeddings_service.model_name,
        dimensions=len(vector),
        sampleVector=vector[:5],
        fullVector=vector,
    )


@router.get("/cache/stats", response_model=CacheStatsResponse)
async def get_cache_stats(
    container: ServiceContainer = Depends(get_container),
) -> CacheStatsResponse:
    return CacheStatsResponse(
        success=True,
        stats=container.embeddings_service.get_cache_stats(),
    )


@router.delete("/cache", response_model=ClearCacheResponse)
async def clear_cache(
    container: ServiceContainer = Depends(get_container),
) -> ClearCacheResponse:
    container.embeddings_service.clear_cache()
    return ClearCacheResponse(
        success=True,
        message="Embedding cache cleared successfully.",
    )
