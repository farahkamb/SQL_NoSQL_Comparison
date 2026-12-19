"""Endpoints securises de rapports Markdown et de donnees historiques v1."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.schemas import HistoricalResponse, ReportResponse, ReportsListResponse

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/reports", response_model=ReportsListResponse | ReportResponse)
def get_reports(
    request: Request,
    slug: str | None = Query(
        default=None,
        description="Identifiant autorise (bilan_v2, protocol_v2, results_readme, reports_readme).",
    ),
) -> ReportsListResponse | ReportResponse:
    repo = request.app.state.repository
    if slug is None:
        items = repo.list_reports()
        return ReportsListResponse(count=len(items), reports=items)

    # Protection stricte : whitelist uniquement, aucun chemin arbitraire.
    try:
        return repo.get_report(slug.strip())
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail="Rapport inconnu ou non autorise.",
        )


@router.get("/historical", response_model=HistoricalResponse)
def get_historical(
    request: Request,
    type: str = Query(
        default="10k_v1",
        description="Dataset historique isole : '10k_v1' ou '1m_load_v1'.",
    ),
) -> HistoricalResponse:
    repo = request.app.state.repository
    try:
        data = repo.get_historical(type.strip())
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Dataset historique introuvable : {type}. Valeurs autorisees : ['10k_v1', '1m_load_v1'].",
        )
    return HistoricalResponse(
        dataset_type=type.strip(),
        warning=(
            "Donnees HISTORIQUES v1 (protocole non harmonise). "
            "Ne pas melanger avec les resultats v2.0."
        ),
        count=len(data),
        data=data,
    )
