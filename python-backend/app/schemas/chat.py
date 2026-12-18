from typing import Literal, Optional

from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str


class OllamaMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class Citation(BaseModel):
    chunkId: str
    documentId: str
    filename: str
    score: float
    text: str
    chunkIndex: int
    pageNumber: Optional[int] = None
    sectionHeading: Optional[str] = None


class SessionInfo(BaseModel):
    sessionId: str
    messageCount: int
    lastUpdated: str


class SessionsResponse(BaseModel):
    sessions: list[SessionInfo]


class ClearSessionResponse(BaseModel):
    success: bool
    message: str


class CancelRequestResponse(BaseModel):
    success: bool
    cancelled: bool
    requestId: str
