"""Endpoint des durees d'ingestion, migration, indexation et validation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import SUPPORTED_MODELS, SUPPORTED_VOLUMES
from app.schemas import IngestionResponse
from app.services.repository import INGESTION_METHODOLOGY_NOTES

router = APIRouter(prefix="/api", tags=["ingestion"])

ALLOWED_INGESTION_MODELS = set(SUPPORTED_MODELS) | {"both"}


@router.get("/ingestion", response_model=IngestionResponse)
def get_ingestion(
    request: Request,
    volume: int | None = Query(default=None),
    model: str | None = Query(default=None),
    stage: str | None = Query(default=None),
) -> IngestionResponse:
    if volume is not None and volume not in SUPPORTED_VOLUMES:
        raise HTTPException(
            status_code=400,
            detail=f"Volume invalide : {volume}. Valeurs autorisees : {list(SUPPORTED_VOLUMES)}.",
        )
    norm_model = model.strip().lower() if model else None
    if norm_model is not None and norm_model not in ALLOWED_INGESTION_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Modele invalide : {model}. Valeurs autorisees : {sorted(ALLOWED_INGESTION_MODELS)}.",
        )
    norm_stage = stage.strip() if stage else None

    repo = request.app.state.repository
    rows = repo.get_ingestion(volume=volume, model=norm_model, stage=norm_stage)
    return IngestionResponse(
        protocol_version=repo.settings.protocol_version,
        filters={"volume": volume, "model": norm_model, "stage": norm_stage},
        count=len(rows),
        methodology_notes=INGESTION_METHODOLOGY_NOTES,
        data=rows,
    )
