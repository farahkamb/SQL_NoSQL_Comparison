"""Endpoint des plans d'execution EXPLAIN / EXPLAIN ANALYZE / executionStats."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.config import SUPPORTED_MODELS, SUPPORTED_QUERIES, SUPPORTED_VOLUMES
from app.schemas import ExplainResponse

router = APIRouter(prefix="/api", tags=["explain"])


@router.get("/explain", response_model=ExplainResponse)
def get_explain(
    request: Request,
    volume: int | None = Query(default=None),
    model: str | None = Query(default=None),
    query_id: str | None = Query(default=None),
    include_raw_plan: bool = Query(default=False),
) -> ExplainResponse:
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
    norm_query = query_id.strip().upper() if query_id else None
    if norm_query is not None and norm_query not in SUPPORTED_QUERIES:
        raise HTTPException(
            status_code=400,
            detail=f"Requete invalide : {query_id}. Valeurs autorisees : {list(SUPPORTED_QUERIES)}.",
        )

    repo = request.app.state.repository
    rows, raw_plans = repo.get_explain(
        volume=volume,
        model=norm_model,
        query_id=norm_query,
        include_raw_plan=include_raw_plan,
    )
    return ExplainResponse(
        protocol_version=repo.settings.protocol_version,
        filters={
            "volume": volume,
            "model": norm_model,
            "query_id": norm_query,
            "include_raw_plan": include_raw_plan,
        },
        count=len(rows),
        notes=[
            "Un index scan (IXSCAN) peut etre moins performant qu'un scan sequentiel lorsque "
            "la selectivite est faible (ex : Q4 ~85 % de paiements 'ACCEPTE').",
            "Pour MySQL Q9 et Q10, seul EXPLAIN FORMAT=JSON est execute (requetes d'ecriture) : "
            "actual_exec_time_ms et actual_rows_returned restent null.",
            "estimated_rows_product est propre a MySQL ; keys_examined et docs_or_rows_examined "
            "sont propres a MongoDB executionStats.",
        ],
        data=rows,
        raw_plans=raw_plans,
    )
