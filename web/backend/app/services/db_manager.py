"""Gestion centralisee des connexions live MySQL et MongoDB + introspection."""

from __future__ import annotations

import re
import threading
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.config import DATASET_MAP, ensure_repo_on_sys_path

ensure_repo_on_sys_path()

import mysql.connector  # noqa: E402
from bson import ObjectId  # noqa: E402
from bson.decimal128 import Decimal128  # noqa: E402
from pymongo import MongoClient  # noqa: E402

from common.mysql_config import get_mysql_config  # noqa: E402
from mongodb.config import get_mongo_config  # noqa: E402

SAFE_DB_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,62}$")
ALL_TABLES = (
    "clients",
    "categories",
    "produits",
    "stocks",
    "commandes",
    "lignes_commande",
    "paiements",
    "audit_prix",
)
EMBEDDED_COLLECTIONS = (
    "clients",
    "categories",
    "produits",
    "commandes",
    "audit_prix",
)

_mongo_lock = threading.Lock()
_mongo_client: MongoClient | None = None


def validate_safe_db_name(name: str, label: str = "database") -> str:
    cleaned = (name or "").strip()
    if not SAFE_DB_NAME_RE.match(cleaned):
        raise ValueError(
            f"Nom de base invalide pour {label} (lettres, chiffres et '_' uniquement, 2-63 caracteres)."
        )
    return cleaned


def resolve_dataset(dataset: str = "10k") -> dict[str, Any]:
    key = (dataset or "10k").strip().lower()
    if key in ("10000", "10k"):
        return dict(DATASET_MAP["10k"])
    if key in ("100000", "100k"):
        return dict(DATASET_MAP["100k"])
    if key in ("1000000", "1m"):
        return dict(DATASET_MAP["1m"])
    raise ValueError(f"Dataset inconnu : '{dataset}'. Valeurs autorisees : 10k, 100k, 1m.")


def get_mysql_connection(database: str, autocommit: bool = False):
    """Ouvre une nouvelle connexion MySQL parametree via .env (sans secret expose)."""
    safe_db = validate_safe_db_name(database, "mysql_db")
    cfg = get_mysql_config(database=safe_db, autocommit=autocommit)
    cfg["connection_timeout"] = 5
    return mysql.connector.connect(**cfg)


def get_mysql_server_connection():
    """Ouvre une connexion MySQL sans base cible specifique (pour status / listing)."""
    cfg = get_mysql_config(database=None, autocommit=True)
    cfg.pop("database", None)
    cfg["connection_timeout"] = 4
    return mysql.connector.connect(**cfg)


def get_mongo_client() -> MongoClient:
    """Retourne un MongoClient partage configure via mongodb.config."""
    global _mongo_client
    with _mongo_lock:
        if _mongo_client is None:
            mongo_cfg = get_mongo_config()
            _mongo_client = MongoClient(
                mongo_cfg.uri,
                serverSelectionTimeoutMS=4000,
                connectTimeoutMS=4000,
                socketTimeoutMS=120000,
            )
        return _mongo_client


def close_mongo_client() -> None:
    global _mongo_client
    with _mongo_lock:
        if _mongo_client is not None:
            try:
                _mongo_client.close()
            except Exception:
                pass
            _mongo_client = None


def sanitize_error_message(error: Any) -> str:
    """Masque toute URI MongoDB ou mot de passe potentiel dans un message d'erreur."""
    text = str(error)
    text = re.sub(r"mongodb(\+srv)?://[^\s'\"<>]+", "mongodb://[REDACTED]", text, flags=re.I)
    text = re.sub(r"password=[^\s&;]+", "password=[REDACTED]", text, flags=re.I)
    return text


def serialize_value(value: Any) -> Any:
    """Convertit Decimal128, Decimal, datetime, date, ObjectId en types JSON propres."""
    if value is None:
        return None
    if isinstance(value, Decimal128):
        return float(value.to_decimal())
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {str(k): serialize_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_value(v) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def get_mysql_entity_counts(database: str, fast: bool = False) -> dict[str, int]:
    """Compte les lignes par table MySQL (exact par defaut ou estime si fast=True)."""
    conn = get_mysql_connection(database, autocommit=True)
    cur = conn.cursor()
    counts: dict[str, int] = {}
    try:
        if fast:
            cur.execute(
                """
                SELECT TABLE_NAME, TABLE_ROWS
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = %s
                """,
                (database,),
            )
            found = {row[0]: int(row[1] or 0) for row in cur.fetchall()}
            for t in ALL_TABLES:
                counts[t] = found.get(t, 0)
        else:
            for t in ALL_TABLES:
                cur.execute(f"SELECT COUNT(*) FROM `{t}`")
                counts[t] = int(cur.fetchone()[0])
    finally:
        cur.close()
        conn.close()
    return counts


def get_mongo_ref_counts(db_name: str, fast: bool = False) -> dict[str, int]:
    """Compte les documents par collection pour le modele references."""
    client = get_mongo_client()
    db = client[validate_safe_db_name(db_name, "references_db")]
    existing = set(db.list_collection_names())
    counts: dict[str, int] = {}
    for col in ALL_TABLES:
        if col not in existing:
            counts[col] = 0
        elif fast:
            counts[col] = int(db[col].estimated_document_count())
        else:
            counts[col] = int(db[col].count_documents({}))
    return counts


def get_mongo_emb_counts(db_name: str, fast: bool = False) -> dict[str, int]:
    """Compte les documents/entites pour le modele imbrique."""
    client = get_mongo_client()
    db = client[validate_safe_db_name(db_name, "embedded_db")]
    existing = set(db.list_collection_names())
    counts: dict[str, int] = {}
    for col in EMBEDDED_COLLECTIONS:
        if col not in existing:
            counts[col] = 0
        elif fast:
            counts[col] = int(db[col].estimated_document_count())
        else:
            counts[col] = int(db[col].count_documents({}))

    if "produits" in existing:
        if fast:
            counts["stocks"] = int(db.produits.estimated_document_count())
        else:
            counts["stocks"] = int(db.produits.count_documents({"stock": {"$type": "object"}}))
    else:
        counts["stocks"] = 0

    if "commandes" in existing:
        if fast:
            counts["paiements"] = int(db.commandes.estimated_document_count())
            # Estime uniquement en mode rapide via echantillon
            sample = list(
                db.commandes.aggregate([
                    {"$sample": {"size": 200}},
                    {"$project": {"n": {"$size": {"$ifNull": ["$lignes_commande", []]}}}},
                ])
            )
            avg_lines = (sum(d["n"] for d in sample) / len(sample)) if sample else 0.0
            counts["lignes_commande"] = int(round(avg_lines * counts["commandes"]))
        else:
            counts["paiements"] = int(
                db.commandes.count_documents({"paiement": {"$type": "object"}})
            )
            res = list(
                db.commandes.aggregate([
                    {"$group": {"_id": None, "total": {"$sum": {"$size": {"$ifNull": ["$lignes_commande", []]}}}}}
                ])
            )
            counts["lignes_commande"] = int(res[0]["total"]) if res else 0
    else:
        counts["paiements"] = 0
        counts["lignes_commande"] = 0

    return counts


def _is_unknown_system_var_error(exc: Exception) -> bool:
    """Retourne True uniquement pour une variable systeme MySQL absente (ex. TiDB)."""
    errno = getattr(exc, "errno", None)
    if errno == 1193:  # ER_UNKNOWN_SYSTEM_VARIABLE
        return True
    msg = str(exc).lower()
    return "unknown system variable" in msg


def get_live_status(dataset: str = "10k") -> dict[str, Any]:
    """Verifie en temps reel la disponibilite de MySQL, MongoDB et des trois modeles."""
    ds = resolve_dataset(dataset)
    fast = ds["volume_orders"] >= 1_000_000

    mysql_status: dict[str, Any] = {
        "connected": False,
        "version": None,
        "engine_label": "MySQL (InnoDB)",
        "database": ds["mysql_db"],
        "available_databases": [],
        "buffer_pool_mib": None,
        "tables": [],
        "counts": {},
        "counts_are_estimated": fast,
        "error": None,
    }
    try:
        conn = get_mysql_server_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT VERSION()")
            version = str(cur.fetchone()[0])
            mysql_status["version"] = version
            if "tidb" in version.lower():
                mysql_status["engine_label"] = "TiDB (MySQL-compatible)"
            try:
                cur.execute("SELECT @@innodb_buffer_pool_size")
                row_bp = cur.fetchone()
                bp = row_bp[0] if row_bp else None
                if bp:
                    mysql_status["buffer_pool_mib"] = round(int(bp) / (1024 * 1024), 2)
            except Exception as bp_exc:
                # TiDB et certains serveurs compatibles MySQL n'exposent pas innodb_buffer_pool_size
                if not _is_unknown_system_var_error(bp_exc):
                    raise
                mysql_status["buffer_pool_mib"] = None
            cur.execute("SHOW DATABASES")
            dbs = [str(r[0]) for r in cur.fetchall() if str(r[0]).startswith("ecommerce")]
            mysql_status["available_databases"] = sorted(dbs)
            mysql_status["connected"] = True
            if ds["mysql_db"] in dbs:
                cur.execute(f"USE `{ds['mysql_db']}`")
                cur.execute("SHOW TABLES")
                mysql_status["tables"] = sorted(str(r[0]) for r in cur.fetchall())
        finally:
            cur.close()
            conn.close()
        if ds["mysql_db"] in mysql_status["available_databases"]:
            mysql_status["counts"] = get_mysql_entity_counts(ds["mysql_db"], fast=fast)
    except Exception as exc:
        mysql_status["error"] = sanitize_error_message(exc)

    mongo_status: dict[str, Any] = {
        "connected": False,
        "version": None,
        "replica_set": None,
        "is_primary": False,
        "cache_mib": None,
        "available_databases": [],
        "error": None,
    }
    ref_status: dict[str, Any] = {
        "connected": False,
        "database": ds["references_db"],
        "collections": [],
        "counts": {},
        "counts_are_estimated": fast,
        "error": None,
    }
    emb_status: dict[str, Any] = {
        "connected": False,
        "database": ds["embedded_db"],
        "collections": [],
        "counts": {},
        "counts_are_estimated": fast,
        "error": None,
    }

    try:
        client = get_mongo_client()
        hello = client.admin.command("hello")
        build = client.admin.command("buildInfo")
        mongo_status["connected"] = True
        mongo_status["version"] = str(build.get("version", "unknown"))
        mongo_status["replica_set"] = hello.get("setName")
        mongo_status["is_primary"] = bool(hello.get("isWritablePrimary", False))
        try:
            ss = client.admin.command("serverStatus")
            wt_cache = ss.get("wiredTiger", {}).get("cache", {})
            max_bytes = wt_cache.get("maximum bytes configured")
            if max_bytes:
                mongo_status["cache_mib"] = round(int(max_bytes) / (1024 * 1024), 2)
        except Exception:
            pass
        all_dbs = sorted(d for d in client.list_database_names() if d.startswith("ecommerce"))
        mongo_status["available_databases"] = all_dbs

        if ds["references_db"] in all_dbs:
            ref_status["connected"] = True
            ref_status["collections"] = sorted(client[ds["references_db"]].list_collection_names())
            ref_status["counts"] = get_mongo_ref_counts(ds["references_db"], fast=fast)
        else:
            ref_status["error"] = f"Base '{ds['references_db']}' introuvable."

        if ds["embedded_db"] in all_dbs:
            emb_status["connected"] = True
            emb_status["collections"] = sorted(client[ds["embedded_db"]].list_collection_names())
            emb_status["counts"] = get_mongo_emb_counts(ds["embedded_db"], fast=fast)
        else:
            emb_status["error"] = f"Base '{ds['embedded_db']}' introuvable."
    except Exception as exc:
        err = sanitize_error_message(exc)
        mongo_status["error"] = err
        ref_status["error"] = err
        emb_status["error"] = err

    datasets_info = []
    for k, meta in DATASET_MAP.items():
        datasets_info.append({
            "key": k,
            "label": meta["label"],
            "volume_orders": meta["volume_orders"],
            "mysql_db": meta["mysql_db"],
            "references_db": meta["references_db"],
            "embedded_db": meta["embedded_db"],
            "mysql_available": meta["mysql_db"] in mysql_status["available_databases"],
            "references_available": meta["references_db"] in mongo_status["available_databases"],
            "embedded_available": meta["embedded_db"] in mongo_status["available_databases"],
        })

    return {
        "active_dataset": ds["key"],
        "active_volume_orders": ds["volume_orders"],
        "mysql": mysql_status,
        "mongodb": mongo_status,
        "models": {
            "mysql": mysql_status,
            "references": ref_status,
            "embedded": emb_status,
        },
        "datasets": datasets_info,
    }


def get_schemas_metadata() -> dict[str, Any]:
    """Retourne la description structuree des trois schemas (MySQL, references, embedded)."""
    return {
        "mysql": {
            "title": "MySQL 26 — Modèle relationnel normalisé (3FN)",
            "engine": "InnoDB (pages 16 KiB)",
            "entity_count": 8,
            "entities": [
                {"name": "clients", "pk": "id_client", "fields": ["id_client", "nom", "email (UNIQUE)", "ville", "region", "date_inscription", "statut ENUM"], "relations": []},
                {"name": "categories", "pk": "id_categorie", "fields": ["id_categorie", "libelle (UNIQUE)"], "relations": []},
                {"name": "produits", "pk": "id_produit", "fields": ["id_produit", "id_categorie (FK)", "nom", "prix DECIMAL(10,2)", "actif BOOL"], "relations": ["→ categories.id_categorie"]},
                {"name": "stocks", "pk": "id_produit", "fields": ["id_produit (PK/FK)", "quantite INT", "seuil_alerte INT"], "relations": ["→ produits.id_produit (1:1)"]},
                {"name": "commandes", "pk": "id_commande", "fields": ["id_commande", "id_client (FK)", "date_commande", "statut ENUM", "montant_total DECIMAL(12,2)", "ville_livraison"], "relations": ["→ clients.id_client"]},
                {"name": "lignes_commande", "pk": "id_ligne", "fields": ["id_ligne", "id_commande (FK)", "id_produit (FK)", "quantite", "prix_unitaire DECIMAL(10,2)"], "relations": ["→ commandes.id_commande", "→ produits.id_produit"]},
                {"name": "paiements", "pk": "id_paiement", "fields": ["id_paiement", "id_commande (FK UNIQUE)", "date_paiement", "mode_paiement ENUM", "montant DECIMAL(12,2)", "statut ENUM"], "relations": ["→ commandes.id_commande (1:1)"]},
                {"name": "audit_prix", "pk": "id_audit", "fields": ["id_audit", "id_produit", "ancien_prix", "nouveau_prix", "date_modification", "utilisateur"], "relations": ["trace transactionnelle Q10"]},
            ],
        },
        "references": {
            "title": "MongoDB — Modèle orienté documents avec références",
            "engine": "WiredTiger (compression Snappy)",
            "entity_count": 8,
            "entities": [
                {"name": "clients", "pk": "_id", "fields": ["_id (id_client)", "nom", "email (UNIQUE)", "ville", "region", "date_inscription", "statut"], "relations": []},
                {"name": "categories", "pk": "_id", "fields": ["_id (id_categorie)", "libelle (UNIQUE)"], "relations": []},
                {"name": "produits", "pk": "_id", "fields": ["_id (id_produit)", "id_categorie", "nom", "prix (Decimal128)", "actif (bool)"], "relations": ["ref id_categorie → categories._id"]},
                {"name": "stocks", "pk": "_id", "fields": ["_id (id_produit)", "quantite", "seuil_alerte"], "relations": ["ref _id → produits._id (1:1)"]},
                {"name": "commandes", "pk": "_id", "fields": ["_id (id_commande)", "id_client", "date_commande", "statut", "montant_total (Decimal128)", "ville_livraison"], "relations": ["ref id_client → clients._id"]},
                {"name": "lignes_commande", "pk": "_id", "fields": ["_id (id_ligne)", "id_commande", "id_produit", "quantite", "prix_unitaire (Decimal128)"], "relations": ["ref id_commande", "ref id_produit"]},
                {"name": "paiements", "pk": "_id", "fields": ["_id (id_paiement)", "id_commande (UNIQUE)", "date_paiement", "mode_paiement", "montant (Decimal128)", "statut"], "relations": ["ref id_commande → commandes._id"]},
                {"name": "audit_prix", "pk": "_id", "fields": ["_id (id_audit)", "id_produit", "ancien_prix", "nouveau_prix", "date_modification", "utilisateur"], "relations": ["trace transactionnelle Q10"]},
            ],
        },
        "embedded": {
            "title": "MongoDB — Modèle orienté documents imbriqués",
            "engine": "WiredTiger (compression Snappy)",
            "entity_count": 5,
            "entities": [
                {"name": "clients", "pk": "_id", "fields": ["_id (id_client)", "nom", "email (UNIQUE)", "ville", "region", "date_inscription", "statut"], "relations": ["référentiel principal"]},
                {"name": "categories", "pk": "_id", "fields": ["_id (id_categorie)", "libelle (UNIQUE)"], "relations": ["référentiel catégories"]},
                {"name": "produits", "pk": "_id", "fields": ["_id (id_produit)", "id_categorie", "nom", "prix (Decimal128)", "actif", "stock { quantite, seuil_alerte }"], "relations": ["stock imbriqué 1:1"]},
                {"name": "commandes", "pk": "_id", "fields": ["_id (id_commande)", "date_commande", "statut", "montant_total (Decimal128)", "ville_livraison", "client { ... }", "lignes_commande [ { id_ligne, id_produit, id_categorie, nom_produit, quantite, prix_unitaire } ]", "paiement { id_paiement, date_paiement, mode_paiement, montant, statut } | null"], "relations": ["dénormalisé : 0 $lookup sur Q2/Q7"]},
                {"name": "audit_prix", "pk": "_id", "fields": ["_id (id_audit)", "id_produit", "ancien_prix", "nouveau_prix", "date_modification", "utilisateur"], "relations": ["trace transactionnelle Q10"]},
            ],
        },
    }
