"""Endpoints de synthese generale et metadonnees de volumes."""

from fastapi import APIRouter, Request

from app.schemas import OverviewResponse, VolumesResponse

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=OverviewResponse)
def get_overview(request: Request) -> OverviewResponse:
    return request.app.state.repository.get_overview()


@router.get("/volumes", response_model=VolumesResponse)
def get_volumes(request: Request) -> VolumesResponse:
    repo = request.app.state.repository
    volumes = [repo.volumes[v] for v in sorted(repo.volumes.keys())]
    return VolumesResponse(
        protocol_version=repo.settings.protocol_version,
        count=len(volumes),
        volumes=volumes,
    )
