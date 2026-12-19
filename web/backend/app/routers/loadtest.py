"""Routes de tests de charge controles, stockage live et recommandations."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.services.db_manager import sanitize_error_message
from app.services.loadtest_service import (
    compute_recommendations,
    get_live_storage,
    loadtest_manager,
)

router = APIRouter(prefix="/api/lab", tags=["lab-loadtest"])


class LoadTestStartPayload(BaseModel):
    dataset: str = "10k"
    models: list[str] = Field(default_factory=lambda: ["mysql", "references", "embedded"])
    queries: list[str] = Field(default_factory=lambda: ["Q1", "Q2", "Q5", "Q7"])
    warmups: int = Field(default=1, ge=0, le=5)
    repetitions: int = Field(default=5, ge=1, le=30)
    confirm_large: bool = False


@router.get("/storage/live")
def read_live_storage(dataset: str = Query("10k")):
    try:
        return get_live_storage(dataset=dataset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/loadtest/start")
def start_loadtest(body: LoadTestStartPayload):
    try:
        return loadtest_manager.start(
            dataset=body.dataset,
            models=body.models,
            queries=body.queries,
            warmups=body.warmups,
            repetitions=body.repetitions,
            confirm_large=body.confirm_large,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.get("/loadtest/status")
def read_loadtest_status():
    return loadtest_manager.get_status()


@router.get("/recommendations")
def read_recommendations(request: Request):
    repo = request.app.state.repository
    return compute_recommendations(repo)
