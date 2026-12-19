"""Endpoint de sante de l'API."""

from fastapi import APIRouter, Request

from app.schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    repo = request.app.state.repository
    settings = request.app.state.settings
    return HealthResponse(
        status="ok" if repo.loaded else "degraded",
        api_version=settings.api_version,
        protocol_version=settings.protocol_version,
        data_loaded=repo.loaded,
        volumes_available=sorted(repo.volumes.keys()),
        models_available=["mysql", "references", "embedded"],
        total_benchmark_executions=sum(v.total_executions for v in repo.volumes.values()),
        total_errors=sum(v.total_errors for v in repo.volumes.values()),
    )
