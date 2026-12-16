import json
import logging
import sys
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="unknown_req")


def get_correlation_id() -> str:
    return correlation_id_ctx.get()


def configure_logging(level: int = logging.INFO) -> None:
    """Configure application logging with clean console output."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not root_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        root_logger.addHandler(handler)


class CorrelationLoggingMiddleware:
    """Pure ASGI middleware that attaches X-Correlation-ID and emits structured JSON logs.

    Implemented as raw ASGI rather than BaseHTTPMiddleware to avoid response
    buffering on SSE streams.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.logger = logging.getLogger("HTTP")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_cid = headers.get(b"x-correlation-id") or headers.get(b"x-request-id")
        correlation_id = (
            raw_cid.decode("utf-8", errors="replace")
            if raw_cid
            else f"req_{uuid4().hex[:8]}"
        )

        token = correlation_id_ctx.set(correlation_id)
        scope.setdefault("state", {})["correlation_id"] = correlation_id

        method = scope.get("method", "")
        path = scope.get("path", "")
        query_bytes = scope.get("query_string", b"")
        url = f"{path}?{query_bytes.decode('utf-8', errors='replace')}" if query_bytes else path
        client = scope.get("client")
        ip = client[0] if client else "unknown"
        user_agent = headers.get(b"user-agent", b"unknown").decode("utf-8", errors="replace")

        start_time = time.perf_counter()
        status_code = 200

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                resp_headers = list(message.get("headers", []))
                resp_headers.append((b"x-correlation-id", correlation_id.encode("utf-8")))
                message = {**message, "headers": resp_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
            duration_ms = round((time.perf_counter() - start_time) * 1000)
            log_payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "INFO",
                "correlationId": correlation_id,
                "method": method,
                "url": url,
                "statusCode": status_code,
                "durationMs": duration_ms,
                "ip": ip,
                "userAgent": user_agent,
            }
            self.logger.info(
                f"[{correlation_id}] {method} {url} {status_code} - {duration_ms}ms | {json.dumps(log_payload)}"
            )
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000)
            err_status = getattr(exc, "status_code", 500)
            error_payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "ERROR",
                "correlationId": correlation_id,
                "method": method,
                "url": url,
                "statusCode": err_status,
                "durationMs": duration_ms,
                "errorName": type(exc).__name__,
                "errorMessage": str(exc),
            }
            self.logger.error(
                f"[{correlation_id}] {method} {url} {err_status} - {duration_ms}ms - Error: {exc} | {json.dumps(error_payload)}"
            )
            raise
        finally:
            correlation_id_ctx.reset(token)
