from typing import Optional

from pydantic import BaseModel


class SearchRequest(BaseModel):
    query: Optional[str] = None
    limit: Optional[int] = None
    documentId: Optional[str] = None


class SearchResult(BaseModel):
    chunkId: str
    documentId: str
    filename: str
    text: str
    expandedText: Optional[str] = None
    chunkIndex: int
    totalChunks: int
    score: float
    pageNumber: Optional[int] = None
    sectionHeading: Optional[str] = None


class SearchResponse(BaseModel):
    success: bool
    query: str
    resultsCount: int
    results: list[SearchResult]


class VectorStoreInfoResponse(BaseModel):
    success: bool
    collection: Optional[str] = None
    pointsCount: Optional[int] = None
    status: Optional[str] = None
    error: Optional[str] = None
