from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.api.dependencies import ServiceContainer, get_container
from app.schemas.chat import (
    CancelRequestResponse,
    ChatRequest,
    ChatResponse,
    ClearSessionResponse,
    SessionsResponse,
)

router = APIRouter(prefix="/chat", tags=["chat"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("", response_model=ChatResponse, status_code=200)
async def chat(
    body: ChatRequest,
    container: ServiceContainer = Depends(get_container),
) -> ChatResponse:
    reply = await container.chat_service.chat(body.message)
    return ChatResponse(reply=reply)


@router.get("/stream")
async def stream(
    request: Request,
    message: str = Query(...),
    requestId: Optional[str] = Query(default=None),
    container: ServiceContainer = Depends(get_container),
) -> StreamingResponse:
    generator = await container.chat_service.stream_chat(
        message,
        request_id=requestId,
        is_disconnected=request.is_disconnected,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/rag/stream")
async def stream_rag(
    request: Request,
    message: str = Query(...),
    documentId: Optional[str] = Query(default=None),
    sessionId: Optional[str] = Query(default=None),
    requestId: Optional[str] = Query(default=None),
    container: ServiceContainer = Depends(get_container),
) -> StreamingResponse:
    generator = await container.chat_service.prepare_rag_stream(
        user_message=message,
        document_id=documentId,
        session_id=sessionId,
        request_id=requestId,
        is_disconnected=request.is_disconnected,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/cancel/{request_id}", response_model=CancelRequestResponse, status_code=200)
async def cancel_chat_request(
    request_id: str,
    container: ServiceContainer = Depends(get_container),
) -> CancelRequestResponse:
    cancelled = container.chat_service.cancel_request(request_id)
    return CancelRequestResponse(
        success=True,
        cancelled=cancelled,
        requestId=request_id,
    )


@router.delete("/sessions/{sessionId}", response_model=ClearSessionResponse, status_code=200)
async def clear_session(
    sessionId: str,
    container: ServiceContainer = Depends(get_container),
) -> ClearSessionResponse:
    container.memory_service.clear_session(sessionId)
    return ClearSessionResponse(
        success=True,
        message=f"Session {sessionId} cleared successfully",
    )


@router.get("/sessions", response_model=SessionsResponse)
async def get_sessions(
    container: ServiceContainer = Depends(get_container),
) -> SessionsResponse:
    return SessionsResponse(sessions=container.memory_service.get_sessions_info())
