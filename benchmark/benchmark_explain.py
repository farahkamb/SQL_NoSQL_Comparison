"""Collecte des plans d'execution EXPLAIN / EXPLAIN ANALYZE (MySQL) et explain('executionStats') (MongoDB)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import mysql.connector
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.benchmark_mysql import QUERIES as MYSQL_QUERIES  # noqa: E402
from benchmark.protocol import (  # noqa: E402
    PROTOCOL_VERSION,
    ensure_safe_output_dir,
    get_environment_metadata,
    sanitize_error,
    select_common_parameters_mongo,
    select_common_parameters_mysql,
    serialize_params,
    volume_output_dir,
    write_csv,
    write_json,
)
from common.mysql_config import get_mysql_config  # noqa: E402
from mongodb.config import get_mongo_config  # noqa: E402


EXPLAIN_FIELDS = [
    "protocol_version",
    "sgbd",
    "model",
    "database",
    "volume_orders",
    "query_id",
    "access_types",
    "indexes_used",
    "has_full_scan",
    "estimated_rows_product",
    "keys_examined",
    "docs_or_rows_examined",
    "actual_exec_time_ms",
    "actual_rows_returned",
    "notes",
]

_ANALYZE_TIME_RE = re.compile(r"actual time=([0-9.]+)\.\.([0-9.]+)\s+rows=([0-9]+)")


def _walk_mysql_plan(node: Any, access_types: list[str], indexes: list[str], est_rows: list[int]) -> None:
    """Extrait les acces, index et lignes estimees pour MySQL 8.0 et MySQL 26.x (schema JSON 2.1)."""
    if isinstance(node, dict):
        if "table" in node and isinstance(node["table"], dict):
            t = node["table"]
            at = t.get("access_type")
            if at:
                access_types.append(f"{t.get('table_name', '?')}:{at}")
            key = t.get("key")
            if key:
                indexes.append(f"{t.get('table_name', '?')}.{key}")
            if "rows_examined_per_scan" in t:
                est_rows.append(int(t["rows_examined_per_scan"]))

        if "table_name" in node and "access_type" in node:
            tname = str(node.get("table_name", "?"))
            if tname != "<temporary>":
                at = str(node.get("access_type", "?"))
                idx_at = node.get("index_access_type")
                access_types.append(f"{tname}:{idx_at or at}")
                idx_name = node.get("index_name")
                if idx_name:
                    indexes.append(f"{tname}.{idx_name}")
                if "estimated_rows" in node and node["estimated_rows"] is not None:
                    est_rows.append(max(1, int(round(float(node["estimated_rows"])))))

        for v in node.values():
            _walk_mysql_plan(v, access_types, indexes, est_rows)
    elif isinstance(node, list):
        for item in node:
            _walk_mysql_plan(item, access_types, indexes, est_rows)


def _walk_mongo_explain(node: Any, stages: list[str], indexes: list[str]) -> None:
    """Collecte les etapes (COLLSCAN, IXSCAN, FETCH, etc.) et noms d'index MongoDB."""
    if isinstance(node, dict):
        st = node.get("stage")
        if st:
            stages.append(str(st))
        idx_name = node.get("indexName")
        if idx_name:
            indexes.append(str(idx_name))
        for k, v in node.items():
            if k in {"inputStage", "inputStages", "queryPlan", "winningPlan", "shards", "executionStages"}:
                _walk_mongo_explain(v, stages, indexes)
    elif isinstance(node, list):
        for item in node:
            _walk_mongo_explain(item, stages, indexes)


def _extract_mongo_stats(explain_doc: dict[str, Any]) -> tuple[list[str], list[str], int, int, int, float]:
    """Extrait stages, indexes, totalKeysExamined, totalDocsExamined, nReturned, executionTimeMillis."""
    stages: list[str] = []
    indexes: list[str] = []
    keys_examined = 0
    docs_examined = 0
    n_returned = 0
    exec_ms = 0.0

    # Format 1 : find / aggregate simple -> queryPlanner + executionStats directement a la racine
    if "executionStats" in explain_doc:
        es = explain_doc["executionStats"]
        keys_examined = int(es.get("totalKeysExamined", 0))
        docs_examined = int(es.get("totalDocsExamined", 0))
        n_returned = int(es.get("nReturned", 0))
        exec_ms = float(es.get("executionTimeMillis", 0.0))
        _walk_mongo_explain(explain_doc.get("queryPlanner", {}), stages, indexes)
        if not stages:
            _walk_mongo_explain(es, stages, indexes)
        return stages, indexes, keys_examined, docs_examined, n_returned, exec_ms

    # Format 2 : aggregate avec stages ($cursor en tete)
    for stage_doc in explain_doc.get("stages", []):
        if "$cursor" in stage_doc:
            cursor_doc = stage_doc["$cursor"]
            es = cursor_doc.get("executionStats", {})
            keys_examined += int(es.get("totalKeysExamined", 0))
            docs_examined += int(es.get("totalDocsExamined", 0))
            n_returned = int(es.get("nReturned", n_returned))
            exec_ms += float(es.get("executionTimeMillis", 0.0))
            _walk_mongo_explain(cursor_doc.get("queryPlanner", {}), stages, indexes)
        else:
            for k, v in stage_doc.items():
                if k.startswith("$"):
                    stages.append(k)
                    if isinstance(v, dict) and "executionTimeMillisEstimate" in v:
                        exec_ms = max(exec_ms, float(v.get("executionTimeMillisEstimate", 0.0)))
    return stages, indexes, keys_examined, docs_examined, n_returned, exec_ms


def _mongo_pipelines_references(params: dict[str, Any]) -> list[tuple[str, str, list[dict[str, Any]]]]:
    sold = ["PAYEE", "EXPEDIEE", "LIVREE"]
    return [
        ("Q1", "commandes", [
            {"$match": {"id_client": params["id_client"]}},
            {"$sort": {"date_commande": -1}},
            {"$project": {"_id": 0, "id_commande": "$_id", "date_commande": 1, "statut": 1, "montant_total": 1, "ville_livraison": 1}},
        ]),
        ("Q2", "commandes", [
            {"$match": {"_id": params["id_commande"]}},
            {"$lookup": {"from": "clients", "localField": "id_client", "foreignField": "_id", "as": "client"}},
            {"$unwind": "$client"},
            {"$lookup": {"from": "lignes_commande", "localField": "_id", "foreignField": "id_commande", "as": "ligne"}},
            {"$unwind": "$ligne"},
            {"$lookup": {"from": "produits", "localField": "ligne.id_produit", "foreignField": "_id", "as": "produit"}},
            {"$unwind": "$produit"},
            {"$lookup": {"from": "paiements", "localField": "_id", "foreignField": "id_commande", "as": "paiement"}},
            {"$unwind": {"path": "$paiement", "preserveNullAndEmptyArrays": True}},
        ]),
        ("Q3", "commandes", [
            {"$match": {"date_commande": {"$gte": params["date_debut"], "$lt": params["date_fin"]}}},
            {"$sort": {"date_commande": 1}},
        ]),
        ("Q4", "paiements", [
            {"$match": {"statut": "ACCEPTE"}},
            {"$group": {"_id": {"annee": {"$year": "$date_paiement"}, "mois": {"$month": "$date_paiement"}}, "nombre_paiements": {"$sum": 1}, "chiffre_affaires": {"$sum": "$montant"}}},
            {"$sort": {"_id.annee": 1, "_id.mois": 1}},
        ]),
        ("Q5", "lignes_commande", [
            {"$group": {"_id": "$id_produit", "quantite_vendue": {"$sum": "$quantite"}, "chiffre_affaires": {"$sum": {"$multiply": ["$quantite", "$prix_unitaire"]}}}},
            {"$lookup": {"from": "produits", "localField": "_id", "foreignField": "_id", "as": "produit"}},
            {"$unwind": "$produit"},
            {"$sort": {"quantite_vendue": -1, "_id": 1}},
            {"$limit": 10},
        ]),
        ("Q6", "commandes", [
            {"$group": {"_id": "$ville_livraison", "nombre_commandes": {"$sum": 1}, "chiffre_affaires": {"$sum": {"$cond": [{"$in": ["$statut", sold]}, "$montant_total", 0]}}}},
            {"$sort": {"nombre_commandes": -1}},
        ]),
        ("Q7", "commandes", [
            {"$match": {"id_client": params["id_client"]}},
            {"$lookup": {"from": "paiements", "localField": "_id", "foreignField": "id_commande", "as": "paiement"}},
            {"$unwind": "$paiement"},
            {"$sort": {"paiement.date_paiement": -1}},
        ]),
        ("Q8", "stocks", [
            {"$match": {"$expr": {"$lte": ["$quantite", "$seuil_alerte"]}}},
            {"$lookup": {"from": "produits", "localField": "_id", "foreignField": "_id", "as": "produit"}},
            {"$unwind": "$produit"},
            {"$lookup": {"from": "categories", "localField": "produit.id_categorie", "foreignField": "_id", "as": "categorie"}},
            {"$unwind": "$categorie"},
            {"$sort": {"quantite": 1}},
        ]),
    ]


def _mongo_pipelines_embedded(params: dict[str, Any]) -> list[tuple[str, str, list[dict[str, Any]]]]:
    sold = ["PAYEE", "EXPEDIEE", "LIVREE"]
    return [
        ("Q1", "commandes", [
            {"$match": {"client.id_client": params["id_client"]}},
            {"$sort": {"date_commande": -1}},
        ]),
        ("Q2", "commandes", [
            {"$match": {"_id": params["id_commande"]}},
            {"$unwind": "$lignes_commande"},
        ]),
        ("Q3", "commandes", [
            {"$match": {"date_commande": {"$gte": params["date_debut"], "$lt": params["date_fin"]}}},
            {"$sort": {"date_commande": 1}},
        ]),
        ("Q4", "commandes", [
            {"$match": {"paiement.statut": "ACCEPTE"}},
            {"$group": {"_id": {"annee": {"$year": "$paiement.date_paiement"}, "mois": {"$month": "$paiement.date_paiement"}}, "nombre_paiements": {"$sum": 1}, "chiffre_affaires": {"$sum": "$paiement.montant"}}},
            {"$sort": {"_id.annee": 1, "_id.mois": 1}},
        ]),
        ("Q5", "commandes", [
            {"$unwind": "$lignes_commande"},
            {"$group": {"_id": "$lignes_commande.id_produit", "nom_produit": {"$first": "$lignes_commande.nom_produit"}, "quantite_vendue": {"$sum": "$lignes_commande.quantite"}}},
            {"$sort": {"quantite_vendue": -1, "_id": 1}},
            {"$limit": 10},
        ]),
        ("Q6", "commandes", [
            {"$group": {"_id": "$ville_livraison", "nombre_commandes": {"$sum": 1}, "chiffre_affaires": {"$sum": {"$cond": [{"$in": ["$statut", sold]}, "$montant_total", 0]}}}},
            {"$sort": {"nombre_commandes": -1}},
        ]),
        ("Q7", "commandes", [
            {"$match": {"client.id_client": params["id_client"], "paiement": {"$type": "object"}}},
            {"$sort": {"paiement.date_paiement": -1}},
        ]),
        ("Q8", "produits", [
            {"$match": {"stock": {"$type": "object"}, "$expr": {"$lte": ["$stock.quantite", "$stock.seuil_alerte"]}}},
            {"$lookup": {"from": "categories", "localField": "id_categorie", "foreignField": "_id", "as": "categorie"}},
            {"$unwind": "$categorie"},
            {"$sort": {"stock.quantite": 1}},
        ]),
    ]


def collect_mongo_explains(db, model: str, params: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    volume_orders = int(db.commandes.count_documents({}))
    specs = _mongo_pipelines_references(params) if model == "references" else _mongo_pipelines_embedded(params)
    rows: list[dict[str, Any]] = []
    raw: dict[str, Any] = {"database": db.name, "_parameters": serialize_params(params)}
    for qid, col, pipeline in specs:
        try:
            exp = db.command({
                "explain": {
                    "aggregate": col,
                    "pipeline": pipeline,
                    "cursor": {},
                },
                "verbosity": "executionStats",
            })
            stages, indexes, k_ex, d_ex, n_ret, exec_ms = _extract_mongo_stats(exp)
            raw[qid] = {"collection": col, "explain": exp}
            unique_indexes = list(dict.fromkeys(indexes))
            rows.append({
                "protocol_version": PROTOCOL_VERSION,
                "sgbd": "MongoDB",
                "model": model,
                "database": db.name,
                "volume_orders": volume_orders,
                "query_id": qid,
                "access_types": "; ".join(list(dict.fromkeys(stages))),
                "indexes_used": "; ".join(f"{col}.{i}" for i in unique_indexes) if unique_indexes else "NONE",
                "has_full_scan": "COLLSCAN" in stages,
                "estimated_rows_product": "",
                "keys_examined": k_ex,
                "docs_or_rows_examined": d_ex,
                "actual_exec_time_ms": round(exec_ms, 3),
                "actual_rows_returned": n_ret,
                "notes": f"MongoDB executionStats on collection '{col}'",
            })
        except Exception as err:
            rows.append({
                "protocol_version": PROTOCOL_VERSION,
                "sgbd": "MongoDB",
                "model": model,
                "database": db.name,
                "volume_orders": volume_orders,
                "query_id": qid,
                "access_types": "",
                "indexes_used": "",
                "has_full_scan": "",
                "estimated_rows_product": "",
                "keys_examined": "",
                "docs_or_rows_examined": "",
                "actual_exec_time_ms": "",
                "actual_rows_returned": "",
                "notes": f"ERROR: {sanitize_error(err)}",
            })
    return rows, raw


def _mysql_params(query_id: str, params: dict[str, Any]) -> tuple | None:
    if query_id in {"Q1", "Q7"}:
        return (params["id_client"],)
    if query_id == "Q2":
        return (params["id_commande"],)
    if query_id == "Q3":
        return (params["date_debut"], params["date_fin"])
    return None


def collect_mysql_explains(conn, database: str, run_analyze: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    cur = conn.cursor()
    summary_rows = []
    raw_plans: dict[str, Any] = {}
    try:
        cur.execute("SELECT COUNT(*) FROM commandes")
        volume_orders = int(cur.fetchone()[0])
        params = select_common_parameters_mysql(cur)
        raw_plans["_parameters"] = serialize_params(params)

        for q in [f"Q{i}" for i in range(1, 9)]:
            sql = MYSQL_QUERIES[q]
            qp = _mysql_params(q, params)
            cur.execute(f"EXPLAIN FORMAT=JSON {sql}", qp)
            plan_obj = json.loads(cur.fetchone()[0])

            access_types: list[str] = []
            indexes: list[str] = []
            est_rows: list[int] = []
            _walk_mysql_plan(plan_obj, access_types, indexes, est_rows)
            has_all = any(at.endswith(":ALL") or at.endswith(":table") for at in access_types)
            est_product = 1
            for r in est_rows:
                est_product *= max(1, r)

            analyze_text = ""
            actual_ms: float | str = ""
            actual_rows: int | str = ""
            notes = ""
            if run_analyze:
                try:
                    cur.execute(f"EXPLAIN ANALYZE {sql}", qp)
                    analyze_text = "\n".join(str(r[0]) for r in cur.fetchall())
                    m = _ANALYZE_TIME_RE.search(analyze_text)
                    if m:
                        actual_ms = round(float(m.group(2)), 6)
                        actual_rows = int(m.group(3))
                except Exception as err:
                    notes = f"EXPLAIN ANALYZE error: {sanitize_error(err)}"

            raw_plans[q] = {"explain_json": plan_obj, "explain_analyze": analyze_text}
            summary_rows.append({
                "protocol_version": PROTOCOL_VERSION,
                "sgbd": "MySQL",
                "model": "mysql",
                "database": database,
                "volume_orders": volume_orders,
                "query_id": q,
                "access_types": "; ".join(access_types),
                "indexes_used": "; ".join(indexes) if indexes else "NONE",
                "has_full_scan": has_all,
                "estimated_rows_product": est_product if est_rows else "",
                "keys_examined": "",
                "docs_or_rows_examined": "",
                "actual_exec_time_ms": actual_ms,
                "actual_rows_returned": actual_rows,
                "notes": notes,
            })

        for q, sql, qp in [
            ("Q9", "UPDATE commandes SET statut = %s WHERE id_commande = %s", (params["nouveau_statut"], params["id_commande"])),
            ("Q10", "UPDATE produits SET prix = %s WHERE id_produit = %s", (params["nouveau_prix"], params["id_produit"])),
        ]:
            cur.execute(f"EXPLAIN FORMAT=JSON {sql}", qp)
            plan_obj = json.loads(cur.fetchone()[0])
            access_types, indexes, est_rows = [], [], []
            _walk_mysql_plan(plan_obj, access_types, indexes, est_rows)
            raw_plans[q] = {"explain_json": plan_obj}
            summary_rows.append({
                "protocol_version": PROTOCOL_VERSION,
                "sgbd": "MySQL",
                "model": "mysql",
                "database": database,
                "volume_orders": volume_orders,
                "query_id": q,
                "access_types": "; ".join(access_types),
                "indexes_used": "; ".join(indexes) if indexes else "NONE",
                "has_full_scan": any(at.endswith(":ALL") or at.endswith(":table") for at in access_types),
                "estimated_rows_product": est_rows[0] if est_rows else "",
                "keys_examined": "",
                "docs_or_rows_examined": "",
                "actual_exec_time_ms": "",
                "actual_rows_returned": "",
                "notes": "EXPLAIN JSON only (write statement; Q10 shows UPDATE produits)",
            })
        return summary_rows, raw_plans, params
    finally:
        cur.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Collecte des plans d'execution (v2.0).")
    parser.add_argument("--models", default="mysql,references,embedded")
    parser.add_argument("--database", default=None)
    parser.add_argument("--db-references", default=None)
    parser.add_argument("--db-embedded", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--no-analyze", action="store_true", help="Desactive EXPLAIN ANALYZE MySQL.")
    args = parser.parse_args()

    requested = [m.strip().lower() for m in args.models.split(",") if m.strip()]
    all_rows: list[dict[str, Any]] = []
    payload: dict[str, Any] = {"environment": get_environment_metadata()}
    params: dict[str, Any] | None = None
    volume_orders: int | None = None

    if "mysql" in requested:
        cfg = get_mysql_config(database=args.database)
        conn = mysql.connector.connect(**cfg)
        try:
            my_rows, my_raw, params = collect_mysql_explains(conn, cfg["database"], run_analyze=not args.no_analyze)
            all_rows.extend(my_rows)
            payload["mysql"] = my_raw
            volume_orders = my_rows[0]["volume_orders"]
            for r in my_rows:
                print(f"  [MySQL {r['query_id']:<3}] indexes={r['indexes_used']} | full_scan={r['has_full_scan']} | ms={r['actual_exec_time_ms']}")
        finally:
            conn.close()

    mongo_req = [m for m in requested if m in {"references", "embedded"}]
    if mongo_req:
        try:
            mcfg = get_mongo_config()
            ref_name = args.db_references or mcfg.db_references
            emb_name = args.db_embedded or mcfg.db_embedded
            with MongoClient(mcfg.uri, serverSelectionTimeoutMS=5000) as client:
                client.admin.command("ping")
                if params is None:
                    params = select_common_parameters_mongo(client[ref_name])
                payload["mongodb"] = {}
                for m in mongo_req:
                    db = client[ref_name if m == "references" else emb_name]
                    m_rows, m_raw = collect_mongo_explains(db, m, params)
                    all_rows.extend(m_rows)
                    payload["mongodb"][m] = m_raw
                    if volume_orders is None and m_rows:
                        volume_orders = m_rows[0]["volume_orders"]
                    for r in m_rows:
                        print(f"  [Mongo/{m:<10} {r['query_id']:<3}] stages={r['access_types']} | indexes={r['indexes_used']} | docs={r['docs_or_rows_examined']} | ms={r['actual_exec_time_ms']}")
        except Exception as err:
            msg = sanitize_error(err)
            payload["mongodb_error"] = msg
            print(f"[INFO] MongoDB non disponible : {msg}")

    if not all_rows or volume_orders is None:
        raise RuntimeError("Aucun plan d'execution collecte.")

    out_dir = ensure_safe_output_dir(
        Path(args.output_dir) if args.output_dir else volume_output_dir(volume_orders)
    )
    write_csv(out_dir / "explain_summary.csv", all_rows, EXPLAIN_FIELDS)
    write_json(out_dir / "explain_plans.json", payload)
    print(f"[EXPORT] {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
