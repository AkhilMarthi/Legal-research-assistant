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

    limit = body.limit if body.limit and body.limit > 0 else 4
    query = body.query.strip()

    query_vector = await container.embeddings_service.generate_embedding(query)
    results = await container.vector_store_service.search_similar(
        query_vector,
        limit,
        body.documentId,
    )

    return SearchResponse(
        success=True,
        query=query,
        resultsCount=len(results),
        results=results,
    )
