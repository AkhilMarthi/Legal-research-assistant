from typing import Literal, Optional

from pydantic import BaseModel

DocumentStatus = Literal[
    "uploaded",
    "parsing",
    "parsed",
    "chunked",
    "embedding",
    "indexed",
    "failed",
]


class ChunkMetadata(BaseModel):
    documentId: str
    originalName: str
    chunkIndex: int
    totalChunks: int
    pageNumber: Optional[int] = None
    sectionHeading: Optional[str] = None


class DocumentChunk(BaseModel):
    id: str
    documentId: str
    chunkIndex: int
    content: str
    characterCount: int
    metadata: ChunkMetadata


class DocumentMeta(BaseModel):
    id: str
    filename: str
    originalName: str
    mimetype: str
    size: int
    path: str
    status: DocumentStatus
    uploadedAt: str
    extractedText: Optional[str] = None
    previewText: Optional[str] = None
    pageCount: Optional[int] = None
    ocrPagesCount: Optional[int] = None
    characterCount: Optional[int] = None
    chunkCount: Optional[int] = None
    error: Optional[str] = None


class DocumentTextResponse(BaseModel):
    text: str
    pageCount: int
    originalName: str


class DeleteDocumentResponse(BaseModel):
    success: bool
