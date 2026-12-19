"""Endpoint de comparaison du stockage SQL / NoSQL."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import SUPPORTED_MODELS, SUPPORTED_VOLUMES
from app.schemas import StorageResponse

router = APIRouter(prefix="/api", tags=["storage"])


@router.get("/storage", response_model=StorageResponse)
def get_storage(
    request: Request,
    volume: int | None = Query(default=None),
    model: str | None = Query(default=None),
    include_details: bool = Query(default=False),
) -> StorageResponse:
    if volume is not None and volume not in SUPPORTED_VOLUMES:
        raise HTTPException(
            status_code=400,
            detail=f"Volume invalide : {volume}. Valeurs autorisees : {list(SUPPORTED_VOLUMES)}.",
        )
    norm_model = model.strip().lower() if model else None
    if norm_model is not None and norm_model not in SUPPORTED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Modele invalide : {model}. Valeurs autorisees : {list(SUPPORTED_MODELS)}.",
        )

    repo = request.app.state.repository
    rows, details = repo.get_storage(
        volume=volume,
        model=norm_model,
        include_details=include_details,
    )
    return StorageResponse(
        protocol_version=repo.settings.protocol_version,
        filters={"volume": volume, "model": norm_model, "include_details": include_details},
        count=len(rows),
        caveat=repo.storage_caveat,
        data=rows,
        details=details,
    )
