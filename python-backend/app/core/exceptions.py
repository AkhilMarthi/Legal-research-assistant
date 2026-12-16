import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_correlation_id

logger = logging.getLogger("AllExceptionsFilter")


def _build_error_payload(
    status_code: int,
    request: Request,
    error: Any,
) -> dict[str, Any]:
    correlation_id = getattr(request.state, "correlation_id", None) or get_correlation_id()
    path = request.url.path
    if request.url.query:
        path = f"{path}?{request.url.query}"

    return {
        "statusCode": status_code,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "path": path,
        "correlationId": correlation_id,
        "error": error,
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers matching NestJS AllExceptionsFilter format."""

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        payload = _build_error_payload(exc.status_code, request, exc.detail)
        logger.error(
            f"[{payload['correlationId']}] {request.method} {payload['path']} failed ({exc.status_code}): {exc.detail}"
        )
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        messages = [
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        ]
        error_msg = messages if len(messages) > 1 else (messages[0] if messages else "Bad Request")
        payload = _build_error_payload(
            status.HTTP_400_BAD_REQUEST, request, error_msg
        )
        logger.error(
            f"[{payload['correlationId']}] {request.method} {payload['path']} failed (400): {error_msg}"
        )
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        payload = _build_error_payload(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            request,
            str(exc) or "Internal Server Error",
        )
        logger.exception(
            f"[{payload['correlationId']}] {request.method} {payload['path']} failed (500): {exc}"
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload,
        )
