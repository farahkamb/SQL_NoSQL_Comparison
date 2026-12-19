"""Routes CRUD e-commerce reelles (clients, produits, stocks, commandes)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import ecommerce_service as svc
from app.services.db_manager import sanitize_error_message

router = APIRouter(prefix="/api/ecommerce", tags=["ecommerce"])


class ClientCreatePayload(BaseModel):
    nom: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=150)
    ville: str = Field(min_length=1, max_length=80)
    region: str = Field(min_length=1, max_length=80)
    date_inscription: str | None = None
    statut: str = "ACTIF"


class ClientUpdatePayload(BaseModel):
    nom: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=150)
    ville: str | None = Field(default=None, max_length=80)
    region: str | None = Field(default=None, max_length=80)
    statut: str | None = None


class ProductCreatePayload(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    id_categorie: int = Field(ge=1)
    prix: float = Field(ge=0)
    actif: bool = True
    quantite: int = Field(default=0, ge=0)
    seuil_alerte: int = Field(default=10, ge=0)


class ProductUpdatePayload(BaseModel):
    nom: str | None = Field(default=None, max_length=150)
    id_categorie: int | None = Field(default=None, ge=1)
    prix: float | None = Field(default=None, ge=0)
    actif: bool | None = None


class StockUpdatePayload(BaseModel):
    quantite: int = Field(ge=0)
    seuil_alerte: int | None = Field(default=None, ge=0)


class OrderItemPayload(BaseModel):
    id_produit: int = Field(ge=1)
    quantite: int = Field(ge=1, le=1000)


class OrderCreatePayload(BaseModel):
    id_client: int = Field(ge=1)
    ville_livraison: str = Field(min_length=1, max_length=80)
    statut: str = "PAYEE"
    items: list[OrderItemPayload] = Field(min_length=1)
    mode_paiement: str | None = "CARTE"
    statut_paiement: str = "ACCEPTE"


def _handle(fn):
    try:
        return fn()
    except svc.EntityNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except svc.EntityConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=sanitize_error_message(exc)) from exc


@router.get("/{model}/categories")
def get_categories(model: str, dataset: str = Query("10k")):
    return _handle(lambda: {"model": model, "dataset": dataset, "items": svc.list_categories(model, dataset)})


@router.get("/{model}/clients")
def get_clients(
    model: str,
    dataset: str = Query("10k"),
    search: str | None = Query(None),
    statut: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return _handle(lambda: svc.list_clients(model, dataset, search, statut, page, page_size))


@router.get("/{model}/clients/{client_id}")
def get_client(model: str, client_id: int, dataset: str = Query("10k")):
    return _handle(lambda: svc.get_client_detail(model, client_id, dataset))


@router.post("/{model}/clients", status_code=201)
def post_client(model: str, body: ClientCreatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.create_client(model, body.model_dump(), dataset))


@router.put("/{model}/clients/{client_id}")
def put_client(model: str, client_id: int, body: ClientUpdatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.update_client(model, client_id, body.model_dump(exclude_none=True), dataset))


@router.delete("/{model}/clients/{client_id}")
def remove_client(model: str, client_id: int, dataset: str = Query("10k")):
    return _handle(lambda: svc.delete_client(model, client_id, dataset))


@router.get("/{model}/products")
def get_products(
    model: str,
    dataset: str = Query("10k"),
    search: str | None = Query(None),
    id_categorie: int | None = Query(None),
    low_stock_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return _handle(lambda: svc.list_products(model, dataset, search, id_categorie, low_stock_only, page, page_size))


@router.post("/{model}/products", status_code=201)
def post_product(model: str, body: ProductCreatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.create_product(model, body.model_dump(), dataset))


@router.put("/{model}/products/{product_id}")
def put_product(model: str, product_id: int, body: ProductUpdatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.update_product(model, product_id, body.model_dump(exclude_none=True), dataset))


@router.patch("/{model}/stocks/{product_id}")
def patch_stock(model: str, product_id: int, body: StockUpdatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.update_stock(model, product_id, body.quantite, body.seuil_alerte, dataset))


@router.delete("/{model}/products/{product_id}")
def remove_product(model: str, product_id: int, dataset: str = Query("10k")):
    return _handle(lambda: svc.delete_product(model, product_id, dataset))


@router.get("/{model}/orders")
def get_orders(
    model: str,
    dataset: str = Query("10k"),
    statut: str | None = Query(None),
    id_client: int | None = Query(None),
    search_ville: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return _handle(lambda: svc.list_orders(model, dataset, statut, id_client, search_ville, page, page_size))


@router.get("/{model}/orders/{order_id}")
def get_order(model: str, order_id: int, dataset: str = Query("10k")):
    return _handle(lambda: svc.get_order_detail(model, order_id, dataset))


@router.post("/{model}/orders", status_code=201)
def post_order(model: str, body: OrderCreatePayload, dataset: str = Query("10k")):
    return _handle(lambda: svc.create_order(model, body.model_dump(), dataset))
