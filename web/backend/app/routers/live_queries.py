"""Routes d'execution live et comparaison cote a cote des 10 requetes Q1-Q10."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import queries_service as svc
from app.services.db_manager import sanitize_error_message

router = APIRouter(prefix="/api/lab/queries", tags=["lab-queries"])


class ExecuteQueryPayload(BaseModel):
    query_id: str
    model: str = "mysql"
    dataset: str = "10k"
    params: dict[str, Any] = Field(default_factory=dict)
    confirm_write: bool = False
    dry_run_rollback: bool = True


class CompareQueryPayload(BaseModel):
    query_id: str
    models: list[str] = Field(default_factory=lambda: ["mysql", "references", "embedded"])
    dataset: str = "10k"
    params: dict[str, Any] = Field(default_factory=dict)
    confirm_write: bool = False
    dry_run_rollback: bool = True


@router.get("/catalog")
def get_catalog():
    return {"count": len(svc.QUERY_CATALOG_FULL), "queries": svc.QUERY_CATALOG_FULL}


@router.get("/defaults")
def get_defaults(dataset: str = Query("10k")):
    try:
        return svc.get_default_params(dataset=dataset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/execute")
def execute_query(body: ExecuteQueryPayload):
    try:
        return svc.execute_single_query(
            query_id=body.query_id,
            model=body.model,
            dataset=body.dataset,
            params=body.params,
            confirm_write=body.confirm_write,
            dry_run_rollback=body.dry_run_rollback,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/compare")
def compare_query(body: CompareQueryPayload):
    try:
        return svc.compare_query_across_models(
            query_id=body.query_id,
            models=body.models,
            dataset=body.dataset,
            params=body.params,
            confirm_write=body.confirm_write,
            dry_run_rollback=body.dry_run_rollback,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc
