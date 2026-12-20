"""Service reel de gestion des index, plans EXPLAIN / executionStats et comparaison avant/apres."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from pymongo import ASCENDING, DESCENDING
import mysql.connector

from app.config import ensure_repo_on_sys_path
from app.services.db_manager import (
    get_mongo_client,
    get_mysql_connection,
    resolve_dataset,
    sanitize_error_message,
)
from app.services.queries_service import execute_single_query, get_default_params

ensure_repo_on_sys_path()

from benchmark.benchmark_explain import (  # noqa: E402
    _extract_mongo_stats,
    _walk_mysql_plan,
)
from benchmark.benchmark_mysql import QUERIES as MYSQL_QUERIES  # noqa: E402

SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,62}$")
SAFE_INDEX_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{1,60}$")

ALLOWED_ENTITIES_MYSQL = frozenset({
    "clients", "categories", "produits", "stocks",
    "commandes", "lignes_commande", "paiements", "audit_prix",
})
ALLOWED_ENTITIES_MONGO_REF = ALLOWED_ENTITIES_MYSQL
ALLOWED_ENTITIES_MONGO_EMB = frozenset({
    "clients", "categories", "produits", "commandes", "audit_prix",
})

# Index proteges (contraintes metier, cles primaires, uniques, FK)
ESSENTIAL_MONGO_INDEXES = frozenset({
    "_id_",
    "uq_clients_email",
    "uq_categories_libelle",
    "uq_paiement_commande",
    "uq_paiement_id",
    "uq_ligne_id",
})
ESSENTIAL_MYSQL_PREFIXES = ("PRIMARY", "uq_", "fk_")
ESSENTIAL_MYSQL_EXACT = frozenset({
    "idx_commandes_client",
    "idx_lignes_produit",
})


def _validate_ident(val: str, label: str) -> str:
    v = (val or "").strip()
    if not SAFE_IDENT_RE.match(v):
        raise ValueError(f"Identifiant invalide pour {label} : '{val}'.")
    return v


def _validate_index_name(val: str) -> str:
    v = (val or "").strip()
    if not SAFE_INDEX_NAME_RE.match(v):
        raise ValueError("Nom d'index invalide (lettres, chiffres et '_', 2-61 caracteres).")
    return v


def list_indexes(model: str, dataset: str = "10k") -> dict[str, Any]:
    m = (model or "").strip().lower()
    if m not in ("mysql", "references", "embedded"):
        raise ValueError("Modele invalide : mysql, references ou embedded.")
    ds = resolve_dataset(dataset)

    if m == "mysql":
        db_name = str(ds["mysql_db"])
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME, INDEX_TYPE
                FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = %s
                ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
                """,
                (db_name,),
            )
            grouped: dict[tuple[str, str], dict[str, Any]] = {}
            for r in cur.fetchall():
                key = (r["TABLE_NAME"], r["INDEX_NAME"])
                if key not in grouped:
                    idx_name = str(r["INDEX_NAME"])
                    is_unique = int(r["NON_UNIQUE"]) == 0
                    is_essential = (
                        is_unique
                        or idx_name.startswith(ESSENTIAL_MYSQL_PREFIXES)
                        or idx_name in ESSENTIAL_MYSQL_EXACT
                    )
                    grouped[key] = {
                        "entity": r["TABLE_NAME"],
                        "name": idx_name,
                        "fields": [],
                        "unique": is_unique,
                        "type": r["INDEX_TYPE"],
                        "is_essential": is_essential,
                    }
                grouped[key]["fields"].append(r["COLUMN_NAME"])
            items = list(grouped.values())
            return {"model": m, "database": db_name, "count": len(items), "indexes": items}
        finally:
            cur.close()
            conn.close()

    db_name = str(ds["references_db"] if m == "references" else ds["embedded_db"])
    db = get_mongo_client()[db_name]
    items = []
    for col_name in sorted(db.list_collection_names()):
        for idx in db[col_name].list_indexes():
            idx_name = str(idx.get("name", ""))
            is_unique = bool(idx.get("unique", False))
            is_essential = is_unique or idx_name in ESSENTIAL_MONGO_INDEXES
            fields = [f"{k} ({'ASC' if v == 1 else 'DESC' if v == -1 else v})" for k, v in dict(idx["key"]).items()]
            items.append({
                "entity": col_name,
                "name": idx_name,
                "fields": fields,
                "unique": is_unique,
                "type": "BTREE",
                "is_essential": is_essential,
                "partial": "partialFilterExpression" in idx,
            })
    return {"model": m, "database": db_name, "count": len(items), "indexes": items}


def create_custom_index(
    model: str,
    entity: str,
    index_name: str,
    fields: list[dict[str, Any]],
    dataset: str = "10k",
) -> dict[str, Any]:
    m = (model or "").strip().lower()
    if m not in ("mysql", "references", "embedded"):
        raise ValueError("Modele invalide.")
    ds = resolve_dataset(dataset)
    ent = _validate_ident(entity, "entity")
    idx_name = _validate_index_name(index_name)
    if not fields:
        raise ValueError("Indiquez au moins un champ pour creer l'index.")

    if m == "mysql":
        if ent not in ALLOWED_ENTITIES_MYSQL:
            raise ValueError(f"Table MySQL non autorisee : '{ent}'.")
        db_name = str(ds["mysql_db"])
        col_parts = []
        for f in fields:
            col = _validate_ident(str(f.get("field", "")), "field")
            if "." in col:
                raise ValueError("Les noms de colonnes MySQL ne doivent pas contenir '.'.")
            direction = "DESC" if str(f.get("direction", "ASC")).upper() == "DESC" else "ASC"
            col_parts.append(f"`{col}` {direction}")
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor()
        try:
            t0 = time.perf_counter()
            sql = f"CREATE INDEX `{idx_name}` ON `{ent}` ({', '.join(col_parts)})"
            cur.execute(sql)
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
            return {"created": True, "model": m, "database": db_name, "entity": ent, "name": idx_name, "sql": sql, "duration_ms": elapsed_ms}
        finally:
            cur.close()
            conn.close()

    allowed = ALLOWED_ENTITIES_MONGO_REF if m == "references" else ALLOWED_ENTITIES_MONGO_EMB
    if ent not in allowed:
        raise ValueError(f"Collection MongoDB non autorisee : '{ent}'.")
    db_name = str(ds["references_db"] if m == "references" else ds["embedded_db"])
    spec = []
    for f in fields:
        fld = _validate_ident(str(f.get("field", "")), "field")
        direction = DESCENDING if str(f.get("direction", "ASC")).upper() == "DESC" else ASCENDING
        spec.append((fld, direction))
    db = get_mongo_client()[db_name]
    t0 = time.perf_counter()
    created_name = db[ent].create_index(spec, name=idx_name)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {"created": True, "model": m, "database": db_name, "entity": ent, "name": created_name, "fields": spec, "duration_ms": elapsed_ms}


def drop_custom_index(model: str, entity: str, index_name: str, dataset: str = "10k") -> dict[str, Any]:
    m = (model or "").strip().lower()
    if m not in ("mysql", "references", "embedded"):
        raise ValueError("Modele invalide.")
    ds = resolve_dataset(dataset)
    ent = _validate_ident(entity, "entity")
    idx_name = _validate_index_name(index_name)

    # Protection des index essentiels
    existing_info = list_indexes(m, dataset)
    match = next((i for i in existing_info["indexes"] if i["entity"] == ent and i["name"] == idx_name), None)
    if match is None:
        raise ValueError(f"Index '{idx_name}' introuvable sur '{ent}'.")
    if match["is_essential"]:
        raise PermissionError(
            f"Suppression refusee : l'index '{idx_name}' sur '{ent}' est protege (cle primaire, unique ou FK)."
        )

    if m == "mysql":
        if ent not in ALLOWED_ENTITIES_MYSQL:
            raise ValueError(f"Table MySQL non autorisee : '{ent}'.")
        db_name = str(ds["mysql_db"])
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor()
        try:
            cur.execute(f"DROP INDEX `{idx_name}` ON `{ent}`")
            return {"dropped": True, "model": m, "database": db_name, "entity": ent, "name": idx_name}
        finally:
            cur.close()
            conn.close()

    db_name = str(ds["references_db"] if m == "references" else ds["embedded_db"])
    db = get_mongo_client()[db_name]
    db[ent].drop_index(idx_name)
    return {"dropped": True, "model": m, "database": db_name, "entity": ent, "name": idx_name}


def _build_mongo_pipeline(model: str, query_id: str, params: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    from datetime import datetime

    def _dt(raw: Any) -> datetime:
        s = str(raw)
        return datetime.fromisoformat(s[:10])

    SOLD = ["PAYEE", "EXPEDIEE", "LIVREE"]
    if model == "references":
        if query_id == "Q1":
            return "commandes", [{"$match": {"id_client": int(params["id_client"])}}, {"$sort": {"date_commande": -1}}]
        if query_id == "Q2":
            return "commandes", [{"$match": {"_id": int(params["id_commande"])}}, {"$lookup": {"from": "lignes_commande", "localField": "_id", "foreignField": "id_commande", "as": "ligne"}}]
        if query_id == "Q3":
            return "commandes", [{"$match": {"date_commande": {"$gte": _dt(params["date_debut"]), "$lt": _dt(params["date_fin"])}}}, {"$sort": {"date_commande": 1}}]
        if query_id == "Q4":
            return "paiements", [{"$match": {"statut": "ACCEPTE"}}, {"$group": {"_id": {"annee": {"$year": "$date_paiement"}, "mois": {"$month": "$date_paiement"}}, "ca": {"$sum": "$montant"}}}]
        if query_id == "Q5":
            return "lignes_commande", [{"$group": {"_id": "$id_produit", "qte": {"$sum": "$quantite"}}}, {"$sort": {"qte": -1, "_id": 1}}, {"$limit": 10}]
        if query_id == "Q6":
            return "commandes", [{"$group": {"_id": "$ville_livraison", "n": {"$sum": 1}, "ca": {"$sum": {"$cond": [{"$in": ["$statut", SOLD]}, "$montant_total", 0]}}}}]
        if query_id == "Q7":
            return "commandes", [{"$match": {"id_client": int(params["id_client"])}}, {"$lookup": {"from": "paiements", "localField": "_id", "foreignField": "id_commande", "as": "paiement"}}]
        if query_id == "Q8":
            return "stocks", [{"$match": {"$expr": {"$lte": ["$quantite", "$seuil_alerte"]}}}]
    else:
        if query_id == "Q1":
            return "commandes", [{"$match": {"client.id_client": int(params["id_client"])}}, {"$sort": {"date_commande": -1}}]
        if query_id == "Q2":
            return "commandes", [{"$match": {"_id": int(params["id_commande"])}}, {"$unwind": "$lignes_commande"}]
        if query_id == "Q3":
            return "commandes", [{"$match": {"date_commande": {"$gte": _dt(params["date_debut"]), "$lt": _dt(params["date_fin"])}}}, {"$sort": {"date_commande": 1}}]
        if query_id == "Q4":
            return "commandes", [{"$match": {"paiement.statut": "ACCEPTE"}}, {"$group": {"_id": {"annee": {"$year": "$paiement.date_paiement"}, "mois": {"$month": "$paiement.date_paiement"}}, "ca": {"$sum": "$paiement.montant"}}}]
        if query_id == "Q5":
            return "commandes", [{"$unwind": "$lignes_commande"}, {"$group": {"_id": "$lignes_commande.id_produit", "qte": {"$sum": "$lignes_commande.quantite"}}}, {"$sort": {"qte": -1, "_id": 1}}, {"$limit": 10}]
        if query_id == "Q6":
            return "commandes", [{"$group": {"_id": "$ville_livraison", "n": {"$sum": 1}, "ca": {"$sum": {"$cond": [{"$in": ["$statut", SOLD]}, "$montant_total", 0]}}}}]
        if query_id == "Q7":
            return "commandes", [{"$match": {"client.id_client": int(params["id_client"]), "paiement": {"$type": "object"}}}, {"$sort": {"paiement.date_paiement": -1}}]
        if query_id == "Q8":
            return "produits", [{"$match": {"stock": {"$type": "object"}, "$expr": {"$lte": ["$stock.quantite", "$stock.seuil_alerte"]}}}]
    raise ValueError(f"EXPLAIN non supporte pour {query_id} (utiliser Q1-Q8).")


def _parse_mysql_or_tidb_explain_rows(rows: list[tuple[Any, ...]], col_names: list[str]) -> tuple[dict[str, Any], list[str], list[str], list[int]]:
    """Parse un EXPLAIN tabulaire MySQL/TiDB sans lever d'erreur."""
    dict_rows = [dict(zip(col_names, r)) for r in rows]
    access_types: list[str] = []
    indexes: list[str] = []
    est_rows: list[int] = []
    for dr in dict_rows:
        # Format MySQL classique
        if "table" in dr and "type" in dr:
            tbl = str(dr.get("table") or "?")
            at = str(dr.get("type") or "?")
            access_types.append(f"{tbl}:{at}")
            if dr.get("key"):
                indexes.append(f"{tbl}.{dr['key']}")
            if dr.get("rows") is not None:
                try:
                    est_rows.append(max(1, int(float(dr["rows"]))))
                except (ValueError, TypeError):
                    pass
        # Format TiDB (id, estRows, task, access object, operator info)
        elif "id" in dr and "estRows" in dr:
            op_id = str(dr.get("id") or "?")
            acc_obj = str(dr.get("access object") or "")
            access_types.append(op_id)
            if "index:" in acc_obj.lower():
                indexes.append(acc_obj)
            try:
                est_rows.append(max(1, int(round(float(dr["estRows"])))))
            except (ValueError, TypeError):
                pass
    return {"rows": dict_rows}, access_types, indexes, est_rows


def _is_unsupported_explain_json_error(exc: Exception) -> bool:
    """Retourne True uniquement si EXPLAIN FORMAT=JSON n'est pas supporte par le serveur."""
    if isinstance(exc, (mysql.connector.InterfaceError, mysql.connector.OperationalError)):
        return False
    if isinstance(exc, json.JSONDecodeError):
        return True
    errno = getattr(exc, "errno", None)
    if errno in {1064, 1235}:  # ER_PARSE_ERROR, ER_NOT_SUPPORTED_YET
        return True
    msg = str(exc).lower()
    return ("format=json" in msg or "not supported" in msg) and "connection" not in msg


def _is_full_scan_access_list(access_types: list[str]) -> bool:
    for at in access_types:
        low = at.lower()
        if ":all" in low or "table_scan" in low or "tablefullscan" in low:
            return True
    return False


def run_explain(model: str, query_id: str, dataset: str = "10k", params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute EXPLAIN FORMAT=JSON (MySQL/TiDB avec fallback EXPLAIN) ou explain('executionStats') (MongoDB)."""
    m = (model or "").strip().lower()
    qid = (query_id or "").strip().upper()
    if qid not in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"):
        raise ValueError("EXPLAIN est disponible pour les requetes de lecture Q1 a Q8.")
    ds = resolve_dataset(dataset)
    p = params or get_default_params(dataset)

    if m == "mysql":
        db_name = str(ds["mysql_db"])
        sql = MYSQL_QUERIES[qid]
        q_args: tuple[Any, ...] = ()
        if qid in ("Q1", "Q7"):
            q_args = (int(p["id_client"]),)
        elif qid == "Q2":
            q_args = (int(p["id_commande"]),)
        elif qid == "Q3":
            q_args = (str(p["date_debut"])[:10], str(p["date_fin"])[:10])

        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor()
        try:
            explain_type = "EXPLAIN FORMAT=JSON"
            plan_obj: dict[str, Any] = {}
            access_types: list[str] = []
            indexes: list[str] = []
            est_rows: list[int] = []
            try:
                cur.execute(f"EXPLAIN FORMAT=JSON {sql}", q_args)
                fetched = cur.fetchall()
                col_names = [d[0] for d in (cur.description or [])]
                # MySQL 8/26 renvoie 1 ligne avec 1 colonne JSON ; TiDB peut renvoyer plusieurs lignes
                if len(fetched) == 1 and len(fetched[0]) == 1 and isinstance(fetched[0][0], (str, bytes)):
                    parsed = json.loads(fetched[0][0])
                    if isinstance(parsed, dict):
                        plan_obj = parsed
                        _walk_mysql_plan(plan_obj, access_types, indexes, est_rows)
                    else:
                        plan_obj = {"plan": parsed}
                else:
                    explain_type = "EXPLAIN (TiDB/tabulaire)"
                    plan_obj, access_types, indexes, est_rows = _parse_mysql_or_tidb_explain_rows(fetched, col_names)
            except Exception as exp_exc:
                # Repli uniquement si FORMAT=JSON n'est pas supporte ; relancer toute erreur reseau
                if not _is_unsupported_explain_json_error(exp_exc):
                    raise
                cur.execute(f"EXPLAIN {sql}", q_args)
                fetched = cur.fetchall()
                col_names = [d[0] for d in (cur.description or [])]
                explain_type = "EXPLAIN"
                plan_obj, access_types, indexes, est_rows = _parse_mysql_or_tidb_explain_rows(fetched, col_names)

            has_full_scan = _is_full_scan_access_list(access_types)
            return {
                "model": m,
                "database": db_name,
                "query_id": qid,
                "explain_type": explain_type,
                "access_types": access_types,
                "indexes_used": sorted(set(indexes)),
                "has_full_scan": has_full_scan,
                "estimated_rows_product": max(est_rows) if est_rows else None,
                "keys_examined": None,
                "docs_or_rows_examined": None,
                "actual_exec_time_ms": None,
                "raw_plan": plan_obj,
            }
        finally:
            cur.close()
            conn.close()

    if m not in ("references", "embedded"):
        raise ValueError("Modele invalide : mysql, references ou embedded.")
    db_name = str(ds["references_db"] if m == "references" else ds["embedded_db"])
    col_name, pipeline = _build_mongo_pipeline(m, qid, p)
    db = get_mongo_client()[db_name]
    try:
        explain_doc = db.command(
            "explain",
            {"aggregate": col_name, "pipeline": pipeline, "cursor": {}},
            verbosity="executionStats",
        )
        stages, indexes, keys_ex, docs_ex, n_ret, exec_ms = _extract_mongo_stats(explain_doc)
        has_full_scan = "COLLSCAN" in stages
        return {
            "model": m,
            "database": db_name,
            "query_id": qid,
            "explain_type": "explain('executionStats')",
            "collection": col_name,
            "access_types": stages,
            "indexes_used": sorted(set(indexes)),
            "has_full_scan": has_full_scan,
            "estimated_rows_product": None,
            "keys_examined": keys_ex,
            "docs_or_rows_examined": docs_ex,
            "actual_rows_returned": n_ret,
            "actual_exec_time_ms": round(exec_ms, 3),
            "raw_plan": json.loads(json.dumps(explain_doc, default=str)),
        }
    except Exception as exc:
        raise RuntimeError(f"Erreur explain MongoDB : {sanitize_error_message(exc)}") from exc


def compare_index_impact(
    model: str,
    query_id: str,
    entity: str,
    index_name: str,
    fields: list[dict[str, Any]],
    dataset: str = "10k",
    keep_index: bool = False,
) -> dict[str, Any]:
    """Mesure reellement une requete avant et apres creation d'un index temporaire."""
    params = get_default_params(dataset)
    before_res = execute_single_query(query_id, model, dataset, params)
    before_exp = run_explain(model, query_id, dataset, params)

    created = create_custom_index(model, entity, index_name, fields, dataset)
    try:
        after_res = execute_single_query(query_id, model, dataset, params)
        after_exp = run_explain(model, query_id, dataset, params)
    finally:
        if not keep_index:
            try:
                drop_custom_index(model, entity, index_name, dataset)
            except Exception:
                pass

    b_ms = before_res["duration_ms"]
    a_ms = after_res["duration_ms"]
    gain_pct = round(((b_ms - a_ms) / b_ms) * 100, 1) if (b_ms and a_ms is not None and b_ms > 0) else None
    return {
        "model": model,
        "query_id": query_id,
        "dataset": dataset,
        "index_created": created,
        "kept": keep_index,
        "before": {
            "duration_ms": b_ms,
            "indexes_used": before_exp["indexes_used"],
            "has_full_scan": before_exp["has_full_scan"],
            "docs_or_rows_examined": before_exp["docs_or_rows_examined"],
        },
        "after": {
            "duration_ms": a_ms,
            "indexes_used": after_exp["indexes_used"],
            "has_full_scan": after_exp["has_full_scan"],
            "docs_or_rows_examined": after_exp["docs_or_rows_examined"],
        },
        "gain_percent": gain_pct,
    }
