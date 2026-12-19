"""Routes de migration MySQL -> MongoDB et validation reelle d'integrite."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.db_manager import sanitize_error_message
from app.services.migration_service import migration_manager, preview_migration
from app.services.validation_service import run_validation

router = APIRouter(prefix="/api/migration", tags=["migration"])


class MigrationStartPayload(BaseModel):
    source_mysql_db: str = "ecommerce_10k"
    target_ref_db: str = "ecommerce_mig_ref_demo"
    target_emb_db: str = "ecommerce_mig_emb_demo"
    targets: list[str] = Field(default_factory=lambda: ["references", "embedded"])
    batch_size: int = Field(default=1000, ge=100, le=5000)
    replace_existing: bool = False
    confirm_replace: bool = False


class ValidationPayload(BaseModel):
    source_mysql_db: str = "ecommerce_10k"
    target_ref_db: str = "ecommerce_ref_10k"
    target_emb_db: str = "ecommerce_emb_10k"
    sample_size: int = Field(default=200, ge=20, le=1000)


@router.get("/preview")
def get_preview(
    source_mysql_db: str = Query("ecommerce_10k"),
    target_ref_db: str = Query("ecommerce_mig_ref_demo"),
    target_emb_db: str = Query("ecommerce_mig_emb_demo"),
):
    try:
        return preview_migration(source_mysql_db, target_ref_db, target_emb_db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.post("/start")
def start_migration(body: MigrationStartPayload):
    try:
        return migration_manager.start(
            source_mysql_db=body.source_mysql_db,
            target_ref_db=body.target_ref_db,
            target_emb_db=body.target_emb_db,
            targets=body.targets,
            batch_size=body.batch_size,
            replace_existing=body.replace_existing,
            confirm_replace=body.confirm_replace,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.get("/status")
def get_migration_status():
    return migration_manager.get_status()


@router.post("/validate")
def validate_migration(body: ValidationPayload):
    try:
        return run_validation(
            source_mysql_db=body.source_mysql_db,
            target_ref_db=body.target_ref_db,
            target_emb_db=body.target_emb_db,
            sample_size=body.sample_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc
