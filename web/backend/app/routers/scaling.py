"""Endpoint d'analyse de la montee en charge (10k -> 100k -> 1M)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import SUPPORTED_METRICS, SUPPORTED_MODELS, SUPPORTED_QUERIES
from app.schemas import ScalingResponse

router = APIRouter(prefix="/api", tags=["scaling"])


@router.get("/scaling", response_model=ScalingResponse)
def get_scaling(
    request: Request,
    model: str | None = Query(default=None),
    query_id: str | None = Query(default=None),
    metric: str = Query(default="mean_ms"),
) -> ScalingResponse:
    norm_model = model.strip().lower() if model else None
    if norm_model is not None and norm_model not in SUPPORTED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Modele invalide : {model}. Valeurs autorisees : {list(SUPPORTED_MODELS)}.",
        )
    norm_query = query_id.strip().upper() if query_id else None
    if norm_query is not None and norm_query not in SUPPORTED_QUERIES:
        raise HTTPException(
            status_code=400,
            detail=f"Requete invalide : {query_id}. Valeurs autorisees : {list(SUPPORTED_QUERIES)}.",
        )
    if metric not in SUPPORTED_METRICS:
        raise HTTPException(
            status_code=400,
            detail=f"Metrique invalide : {metric}. Valeurs autorisees : {list(SUPPORTED_METRICS)}.",
        )

    repo = request.app.state.repository
    series = repo.get_scaling(model=norm_model, query_id=norm_query, metric=metric)
    return ScalingResponse(
        protocol_version=repo.settings.protocol_version,
        metric=metric,
        filters={"model": norm_model, "query_id": norm_query},
        count=len(series),
        protocol_notes=[
            "10k et 100k utilisent 3 warm-ups / 20 repetitions ; 1M utilise 2 warm-ups / 10 repetitions.",
            "Les ratios sont calcules dynamiquement sur la metrique demandee sans extrapolation.",
        ],
        data=series,
    )
