import asyncio
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends

from app.api.dependencies import ServiceContainer, get_container
from app.schemas.health import HealthResponse, HealthServices

router = APIRouter(tags=["health"])


async def _ping_url(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(url)
            return 200 <= response.status_code < 300
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
async def get_health(
    container: ServiceContainer = Depends(get_container),
) -> HealthResponse:
    settings = container.settings
    ollama_url = f"{settings.ollama_base_url}/api/tags"
    qdrant_url = f"{settings.resolved_qdrant_url}/collections"

    ollama_ok, qdrant_ok = await asyncio.gather(
        _ping_url(ollama_url),
        _ping_url(qdrant_url),
    )

    return HealthResponse(
        status="ok" if (ollama_ok and qdrant_ok) else "degraded",
        timestamp=datetime.now(timezone.utc).isoformat(),
        services=HealthServices(ollama=ollama_ok, qdrant=qdrant_ok),
    )
