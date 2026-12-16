from pydantic import BaseModel


class HealthServices(BaseModel):
    ollama: bool
    qdrant: bool


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    services: HealthServices
