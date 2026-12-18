from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import ServiceContainer, get_container
from app.schemas.vector_store import (
    SearchRequest,
    SearchResponse,
    VectorStoreInfoResponse,
)

router = APIRouter(prefix="/vector-store", tags=["vector-store"])


@router.get(
    "/info",
    response_model=VectorStoreInfoResponse,
    response_model_exclude_none=True,
)
async def get_info(
    container: ServiceContainer = Depends(get_container),
) -> VectorStoreInfoResponse:
    return await container.vector_store_service.get_collection_info()


@router.post("/search", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    container: ServiceContainer = Depends(get_container),
) -> SearchResponse:
    if not body.query or not isinstance(body.query, str) or len(body.query.strip()) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Field "query" is required and cannot be empty.',
        )

    limit = body.limit if body.limit and body.limit > 0 else container.settings.rag_top_k
    candidate_limit = max(limit * 4, container.settings.rag_candidate_k)
    query = body.query.strip()

    query_vector = await container.embeddings_service.generate_embedding(query)
    candidates = await container.vector_store_service.search_similar(
        query_vector,
        candidate_limit,
        body.documentId,
        query_text=query,
    )
    results = await container.reranker_service.rerank(
        query,
        candidates,
        top_k=limit,
        min_score=container.settings.rag_min_score,
        hybrid_mode=container.vector_store_service.supports_hybrid,
    )

    return SearchResponse(
        success=True,
        query=query,
        resultsCount=len(results),
        results=results,
    )
