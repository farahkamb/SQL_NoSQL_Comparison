"""Routes de gestion des index et d'analyse EXPLAIN / executionStats."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import indexes_service as svc
from app.services.db_manager import sanitize_error_message

router = APIRouter(prefix="/api/lab", tags=["lab-indexes"])


class IndexFieldPayload(BaseModel):
    field: str
    direction: str = "ASC"


class CreateIndexPayload(BaseModel):
    model: str
    entity: str
    index_name: str
    fields: list[IndexFieldPayload] = Field(min_length=1)
    dataset: str = "10k"


class ExplainPayload(BaseModel):
    model: str
    query_id: str
    dataset: str = "10k"
    params: dict[str, Any] | None = None


class CompareIndexPayload(BaseModel):
    model: str
    query_id: str
    entity: str
    index_name: str
    fields: list[IndexFieldPayload] = Field(min_length=1)
    dataset: str = "10k"
    keep_index: bool = False


@router.get("/indexes")
def get_indexes(model: str = Query("mysql"), dataset: str = Query("10k")):
    try:
        return svc.list_indexes(model=model, dataset=dataset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/indexes", status_code=201)
def post_index(body: CreateIndexPayload):
    try:
        return svc.create_custom_index(
            model=body.model,
            entity=body.entity,
            index_name=body.index_name,
            fields=[f.model_dump() for f in body.fields],
            dataset=body.dataset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.delete("/indexes")
def remove_index(
    model: str = Query(...),
    entity: str = Query(...),
    index_name: str = Query(...),
    dataset: str = Query("10k"),
):
    try:
        return svc.drop_custom_index(model=model, entity=entity, index_name=index_name, dataset=dataset)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/explain")
def explain_query(body: ExplainPayload):
    try:
        return svc.run_explain(
            model=body.model,
            query_id=body.query_id,
            dataset=body.dataset,
            params=body.params,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/indexes/compare")
def compare_index(body: CompareIndexPayload):
    try:
        return svc.compare_index_impact(
            model=body.model,
            query_id=body.query_id,
            entity=body.entity,
            index_name=body.index_name,
            fields=[f.model_dump() for f in body.fields],
            dataset=body.dataset,
            keep_index=body.keep_index,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc
