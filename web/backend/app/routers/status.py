"""Routes d'etat en temps reel des connexions MySQL/MongoDB et schemas."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services.db_manager import get_live_status, get_schemas_metadata

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status")
def read_live_status(dataset: str = Query("10k", description="Jeu de donnees actif : 10k, 100k, 1m")):
    try:
        return get_live_status(dataset=dataset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/schemas")
def read_schemas():
    return get_schemas_metadata()
