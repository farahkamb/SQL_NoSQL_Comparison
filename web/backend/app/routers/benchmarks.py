"""Endpoints des benchmarks Q1-Q10 et du catalogue des requetes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import (
    SUPPORTED_METRICS,
    SUPPORTED_MODELS,
    SUPPORTED_QUERIES,
    SUPPORTED_VOLUMES,
)
from app.schemas import (
    BenchmarkResponse,
    BenchmarkVolumeDetailResponse,
    QueriesCatalogResponse,
)

router = APIRouter(prefix="/api", tags=["benchmarks"])


def _validate_volume(volume: int | None) -> int | None:
    if volume is not None and volume not in SUPPORTED_VOLUMES:
        raise HTTPException(
            status_code=400,
            detail=f"Volume invalide : {volume}. Valeurs autorisees : {list(SUPPORTED_VOLUMES)}.",
        )
    return volume


def _validate_model(model: str | None) -> str | None:
    if model is None:
        return None
    normalized = model.strip().lower()
    if normalized not in SUPPORTED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Modele invalide : {model}. Valeurs autorisees : {list(SUPPORTED_MODELS)}.",
        )
    return normalized


def _validate_query_id(query_id: str | None) -> str | None:
    if query_id is None:
        return None
    normalized = query_id.strip().upper()
    if normalized not in SUPPORTED_QUERIES:
        raise HTTPException(
            status_code=400,
            detail=f"Requete invalide : {query_id}. Valeurs autorisees : {list(SUPPORTED_QUERIES)}.",
        )
    return normalized


@router.get("/benchmarks", response_model=BenchmarkResponse)
def list_benchmarks(
    request: Request,
    volume: int | None = Query(default=None),
    model: str | None = Query(default=None),
    query_id: str | None = Query(default=None),
    metric: str = Query(default="mean_ms"),
    include_raw: bool = Query(default=False),
) -> BenchmarkResponse:
    _validate_volume(volume)
    norm_model = _validate_model(model)
    norm_query = _validate_query_id(query_id)
    if metric not in SUPPORTED_METRICS:
        raise HTTPException(
            status_code=400,
            detail=f"Metrique invalide : {metric}. Valeurs autorisees : {list(SUPPORTED_METRICS)}.",
        )

    repo = request.app.state.repository
    data, raw, notes = repo.get_benchmarks(
        volume=volume,
        model=norm_model,
        query_id=norm_query,
        include_raw=include_raw,
    )
    return BenchmarkResponse(
        protocol_version=repo.settings.protocol_version,
        filters={
            "volume": volume,
            "model": norm_model,
            "query_id": norm_query,
            "metric": metric,
            "include_raw": include_raw,
        },
        count=len(data),
        protocol_notes=notes,
        data=data,
        raw_count=len(raw) if raw is not None else None,
        raw_executions=raw,
    )


@router.get("/benchmarks/{volume}", response_model=BenchmarkVolumeDetailResponse)
def get_benchmark_by_volume(
    request: Request,
    volume: int,
    model: str | None = Query(default=None),
    query_id: str | None = Query(default=None),
    include_raw: bool = Query(default=False),
) -> BenchmarkVolumeDetailResponse:
    repo = request.app.state.repository
    if volume not in repo.volumes:
        raise HTTPException(
            status_code=404,
            detail=f"Volume introuvable : {volume}. Volumes disponibles : {sorted(repo.volumes.keys())}.",
        )
    norm_model = _validate_model(model)
    norm_query = _validate_query_id(query_id)
    data, raw, _ = repo.get_benchmarks(
        volume=volume,
        model=norm_model,
        query_id=norm_query,
        include_raw=include_raw,
    )
    return BenchmarkVolumeDetailResponse(
        protocol_version=repo.settings.protocol_version,
        volume=repo.volumes[volume],
        count=len(data),
        data=data,
        raw_count=len(raw) if raw is not None else None,
        raw_executions=raw,
    )


@router.get("/queries", response_model=QueriesCatalogResponse)
def get_queries(
    request: Request,
    category: str | None = Query(default=None),
) -> QueriesCatalogResponse:
    allowed = {"read", "aggregation", "write", "write_transaction"}
    if category is not None and category not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Categorie invalide : {category}. Valeurs autorisees : {sorted(allowed)}.",
        )
    repo = request.app.state.repository
    items = repo.get_queries_catalog(category=category)
    return QueriesCatalogResponse(
        protocol_version=repo.settings.protocol_version,
        count=len(items),
        data=items,
    )
