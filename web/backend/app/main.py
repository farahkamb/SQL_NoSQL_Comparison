"""Point d'entree FastAPI pour la plateforme interactive SQL vs NoSQL Comparison."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.routers import (
    benchmarks,
    ecommerce,
    explain,
    health,
    indexes,
    ingestion,
    live_queries,
    loadtest,
    migration,
    overview,
    reports,
    scaling,
    status,
    storage,
)
from app.services.db_manager import close_mongo_client
from app.services.repository import DataRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        repo = DataRepository(cfg)
        repo.load()
        application.state.settings = cfg
        application.state.repository = repo
        yield
        close_mongo_client()

    application = FastAPI(
        title=cfg.api_title,
        version=cfg.api_version,
        description=(
            "Plateforme interactive SQL vs NoSQL (MySQL InnoDB, MongoDB references et MongoDB embedded) : "
            "gestion CRUD e-commerce, migration et validation d'integrite, execution live des 10 requetes, "
            "gestion des index / EXPLAIN, tests de charge controles, recommandations argumentees et "
            "acces en lecture seule aux resultats historiques v1/v2.0."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Routes historiques & resultats v2.0 (lecture seule)
    application.include_router(health.router)
    application.include_router(overview.router)
    application.include_router(benchmarks.router)
    application.include_router(storage.router)
    application.include_router(ingestion.router)
    application.include_router(explain.router)
    application.include_router(scaling.router)
    application.include_router(reports.router)

    # Nouvelles routes interactives (MySQL + MongoDB live)
    application.include_router(status.router)
    application.include_router(ecommerce.router)
    application.include_router(live_queries.router)
    application.include_router(migration.router)
    application.include_router(indexes.router)
    application.include_router(loadtest.router)

    return application


app = create_app()
