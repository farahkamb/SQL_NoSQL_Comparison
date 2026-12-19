"""Collecte des plans d'execution EXPLAIN / EXPLAIN ANALYZE (MySQL) et explain (MongoDB)."""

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
    "actual_exec_time_ms",
    "actual_rows_returned",
    "notes",
]

_ANALYZE_TIME_RE = re.compile(r"actual time=([0-9.]+)\.\.([0-9.]+)\s+rows=([0-9]+)")


def _walk_mysql_plan(node: Any, access_types: list[str], indexes: list[str], est_rows: list[int]) -> None:
    """Extrait les acces, index et lignes estimees pour MySQL 8.0 et MySQL 26.x (schema JSON 2.1)."""
    if isinstance(node, dict):
        # Format MySQL 8.0 (query_block -> table)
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

        # Format MySQL 26.x (json_schema_version 2.1 -> query_plan / inputs)
        if "table_name" in node and "access_type" in node:
            tname = str(node.get("table_name", "?"))
            if tname != "<temporary>":
                at = str(node.get("access_type", "?"))
                idx_at = node.get("index_access_type")
                label = f"{tname}:{idx_at or at}"
                access_types.append(label)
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


def _mysql_params(query_id: str, params: dict[str, Any]) -> tuple | None:
    if query_id in {"Q1", "Q7"}:
        return (params["id_client"],)
    if query_id == "Q2":
        return (params["id_commande"],)
    if query_id == "Q3":
        return (params["date_debut"], params["date_fin"])
    return None


def collect_mysql_explains(conn, database: str, run_analyze: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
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
            json_str = cur.fetchone()[0]
            plan_obj = json.loads(json_str)

            access_types: list[str] = []
            indexes: list[str] = []
            est_rows: list[int] = []
            _walk_mysql_plan(plan_obj, access_types, indexes, est_rows)
            has_all = any(
                at.endswith(":ALL") or at.endswith(":table")
                for at in access_types
            )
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

            raw_plans[q] = {
                "explain_json": plan_obj,
                "explain_analyze": analyze_text,
            }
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
                "actual_exec_time_ms": actual_ms,
                "actual_rows_returned": actual_rows,
                "notes": notes,
            })

        # EXPLAIN JSON (lecture seule, sans modification) pour Q9 et Q10
        write_explains = [
            (
                "Q9",
                "UPDATE commandes SET statut = %s WHERE id_commande = %s",
                (params["nouveau_statut"], params["id_commande"]),
            ),
            (
                "Q10",
                "UPDATE produits SET prix = %s WHERE id_produit = %s",
                (params["nouveau_prix"], params["id_produit"]),
            ),
        ]
        for q, sql, qp in write_explains:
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
                "has_full_scan": any(
                    at.endswith(":ALL") or at.endswith(":table")
                    for at in access_types
                ),
                "estimated_rows_product": est_rows[0] if est_rows else "",
                "actual_exec_time_ms": "",
                "actual_rows_returned": "",
                "notes": "EXPLAIN JSON only (write statement; Q10 shows UPDATE produits)",
            })
        return summary_rows, raw_plans
    finally:
        cur.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Collecte des plans d'execution (v2.0).")
    parser.add_argument("--database", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--no-analyze", action="store_true", help="Desactive EXPLAIN ANALYZE.")
    args = parser.parse_args()

    cfg = get_mysql_config(database=args.database)
    conn = mysql.connector.connect(**cfg)
    try:
        rows, raw = collect_mysql_explains(conn, cfg["database"], run_analyze=not args.no_analyze)
    finally:
        conn.close()

    volume_orders = rows[0]["volume_orders"]
    out_dir = ensure_safe_output_dir(
        Path(args.output_dir) if args.output_dir else volume_output_dir(volume_orders)
    )
    write_csv(out_dir / "explain_summary.csv", rows, EXPLAIN_FIELDS)
    write_json(out_dir / "explain_plans.json", {
        "environment": get_environment_metadata(),
        "mysql": raw,
        "mongodb_note": (
            "Executer avec MongoDB actif pour ajouter explain('executionStats') "
            "des pipelines references et embedded."
        ),
    })

    # Essai non bloquant de diagnostic MongoDB pour transparence.
    try:
        mcfg = get_mongo_config()
        with MongoClient(mcfg.uri, serverSelectionTimeoutMS=2000) as client:
            client.admin.command("ping")
            print("[INFO] MongoDB est joignable (explain MongoDB peut etre ajoute).")
    except Exception as err:
        print(f"[INFO] MongoDB non joignable : {sanitize_error(err)}")

    for r in rows:
        print(
            f"  [OK] {r['query_id']:<3} | indexes={r['indexes_used']} | "
            f"full_scan={r['has_full_scan']} | actual_ms={r['actual_exec_time_ms']}"
        )
    print(f"[EXPORT] {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
