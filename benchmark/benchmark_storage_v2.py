"""Mesure du stockage SQL / NoSQL (protocole v2.0, non destructif).

Distingue explicitement :
- Taille logique (BSON non compresse pour MongoDB ; non disponible nativement sous InnoDB).
- Taille des donnees allouees sur disque (InnoDB non compresse vs WiredTiger compresse).
- Taille des index.
- Nombre exact d'enregistrements par table / collection.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import mysql.connector
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.protocol import (  # noqa: E402
    ALL_TABLES,
    EMBEDDED_COLLECTIONS,
    PROTOCOL_VERSION,
    ensure_safe_output_dir,
    get_environment_metadata,
    sanitize_error,
    volume_output_dir,
    write_csv,
    write_json,
)
from common.mysql_config import get_mysql_config  # noqa: E402
from mongodb.config import get_mongo_config  # noqa: E402


DETAIL_FIELDS = [
    "protocol_version",
    "sgbd",
    "model",
    "database",
    "object_name",
    "engine",
    "row_count",
    "logical_bytes",
    "data_bytes",
    "index_bytes",
    "total_bytes",
    "total_mib",
    "compression_note",
]

SUMMARY_FIELDS = [
    "protocol_version",
    "sgbd",
    "model",
    "database",
    "engine",
    "volume_orders",
    "object_count",
    "total_records",
    "logical_bytes",
    "data_bytes",
    "index_bytes",
    "total_bytes",
    "logical_mib",
    "data_mib",
    "index_mib",
    "total_mib",
    "index_share_percent",
    "bytes_per_order",
    "compression_note",
]


def _mib(val: int | None) -> float | str:
    if val is None:
        return ""
    return round(val / (1024 ** 2), 6)


def measure_mysql_storage(conn, database: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SET SESSION information_schema_stats_expiry = 0")
        cur.execute(
            """
            SELECT TABLE_NAME, ENGINE,
                   COALESCE(DATA_LENGTH, 0) AS data_bytes,
                   COALESCE(INDEX_LENGTH, 0) AS index_bytes
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'
            """,
            (database,),
        )
        info = {r["TABLE_NAME"]: r for r in cur.fetchall()}

        details = []
        total_data = 0
        total_idx = 0
        total_records = 0
        orders = 0
        engines = set()
        note = "InnoDB allocated pages (16 KiB, uncompressed)"

        for table in ALL_TABLES:
            if table not in info:
                raise RuntimeError(f"Table manquante dans {database} : {table}")
            cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
            rc = int(cur.fetchone()["n"])
            d_bytes = int(info[table]["data_bytes"])
            i_bytes = int(info[table]["index_bytes"])
            t_bytes = d_bytes + i_bytes
            eng = str(info[table]["ENGINE"])
            engines.add(eng)
            if table == "commandes":
                orders = rc
            total_data += d_bytes
            total_idx += i_bytes
            total_records += rc
            details.append({
                "protocol_version": PROTOCOL_VERSION,
                "sgbd": "MySQL",
                "model": "mysql",
                "database": database,
                "object_name": table,
                "engine": eng,
                "row_count": rc,
                "logical_bytes": "",
                "data_bytes": d_bytes,
                "index_bytes": i_bytes,
                "total_bytes": t_bytes,
                "total_mib": _mib(t_bytes),
                "compression_note": note,
            })

        total_bytes = total_data + total_idx
        summary = {
            "protocol_version": PROTOCOL_VERSION,
            "sgbd": "MySQL",
            "model": "mysql",
            "database": database,
            "engine": "+".join(sorted(engines)),
            "volume_orders": orders,
            "object_count": len(ALL_TABLES),
            "total_records": total_records,
            "logical_bytes": "",
            "data_bytes": total_data,
            "index_bytes": total_idx,
            "total_bytes": total_bytes,
            "logical_mib": "",
            "data_mib": _mib(total_data),
            "index_mib": _mib(total_idx),
            "total_mib": _mib(total_bytes),
            "index_share_percent": round(total_idx / total_bytes * 100, 2) if total_bytes else 0.0,
            "bytes_per_order": round(total_bytes / orders, 4) if orders else "",
            "compression_note": note,
        }
        return details, summary
    finally:
        cur.close()


def measure_mongo_storage(db, model: str, collections: list[str], engine: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    details = []
    total_logical = 0
    total_data = 0
    total_idx = 0
    total_records = 0
    orders = 0
    note = f"{engine} compressed disk storage (snappy default); logical=uncompressed BSON"

    for col in collections:
        stats = db.command("collStats", col, scale=1)
        rc = int(db[col].count_documents({}))
        l_bytes = int(stats.get("size", 0))
        d_bytes = int(stats.get("storageSize", 0))
        i_bytes = int(stats.get("totalIndexSize", 0))
        t_bytes = d_bytes + i_bytes
        if col == "commandes":
            orders = rc
        total_logical += l_bytes
        total_data += d_bytes
        total_idx += i_bytes
        total_records += rc
        details.append({
            "protocol_version": PROTOCOL_VERSION,
            "sgbd": "MongoDB",
            "model": model,
            "database": db.name,
            "object_name": col,
            "engine": engine,
            "row_count": rc,
            "logical_bytes": l_bytes,
            "data_bytes": d_bytes,
            "index_bytes": i_bytes,
            "total_bytes": t_bytes,
            "total_mib": _mib(t_bytes),
            "compression_note": note,
        })

    total_bytes = total_data + total_idx
    summary = {
        "protocol_version": PROTOCOL_VERSION,
        "sgbd": "MongoDB",
        "model": model,
        "database": db.name,
        "engine": engine,
        "volume_orders": orders,
        "object_count": len(collections),
        "total_records": total_records,
        "logical_bytes": total_logical,
        "data_bytes": total_data,
        "index_bytes": total_idx,
        "total_bytes": total_bytes,
        "logical_mib": _mib(total_logical),
        "data_mib": _mib(total_data),
        "index_mib": _mib(total_idx),
        "total_mib": _mib(total_bytes),
        "index_share_percent": round(total_idx / total_bytes * 100, 2) if total_bytes else 0.0,
        "bytes_per_order": round(total_bytes / orders, 4) if orders else "",
        "compression_note": note,
    }
    return details, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark du stockage v2.0.")
    parser.add_argument("--models", default="mysql,references,embedded")
    parser.add_argument("--database", default=None)
    parser.add_argument("--db-references", default=None)
    parser.add_argument("--db-embedded", default=None)
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    requested = [m.strip().lower() for m in args.models.split(",") if m.strip()]
    details: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    statuses: dict[str, Any] = {}

    if "mysql" in requested:
        conn = None
        try:
            cfg = get_mysql_config(database=args.database)
            conn = mysql.connector.connect(**cfg)
            d, s = measure_mysql_storage(conn, cfg["database"])
            details.extend(d)
            summaries.append(s)
            statuses["mysql"] = "MEASURED"
            print(
                f"[OK] MySQL ({cfg['database']}) : data={s['data_mib']:.4f} MiB | "
                f"index={s['index_mib']:.4f} MiB | total={s['total_mib']:.4f} MiB | "
                f"{s['bytes_per_order']} B/cmd"
            )
        except Exception as err:
            statuses["mysql"] = f"UNAVAILABLE: {sanitize_error(err)}"
            print(f"[INDISPONIBLE] MySQL : {sanitize_error(err)}")
        finally:
            if conn is not None and conn.is_connected():
                conn.close()

    mongo_req = [m for m in requested if m in {"references", "embedded"}]
    if mongo_req:
        client = None
        try:
            mcfg = get_mongo_config()
            ref_db_name = args.db_references or mcfg.db_references
            emb_db_name = args.db_embedded or mcfg.db_embedded
            if ref_db_name == emb_db_name:
                raise RuntimeError("--db-references et --db-embedded doivent designer deux bases distinctes.")
            client = MongoClient(mcfg.uri, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")
            engine = client.admin.command("serverStatus")["storageEngine"]["name"]
            for m in mongo_req:
                db_name = ref_db_name if m == "references" else emb_db_name
                cols = ALL_TABLES if m == "references" else EMBEDDED_COLLECTIONS
                d, s = measure_mongo_storage(client[db_name], m, cols, engine)
                details.extend(d)
                summaries.append(s)
                statuses[m] = "MEASURED"
                print(
                    f"[OK] MongoDB {m} ({db_name}) : logical={s['logical_mib']:.4f} MiB | "
                    f"data={s['data_mib']:.4f} MiB | index={s['index_mib']:.4f} MiB | "
                    f"total={s['total_mib']:.4f} MiB"
                )
        except Exception as err:
            msg = sanitize_error(err)
            for m in mongo_req:
                if m not in statuses:
                    statuses[m] = f"UNAVAILABLE: {msg}"
                    print(f"[INDISPONIBLE] MongoDB {m} : {msg}")
        finally:
            if client is not None:
                client.close()

    if not summaries:
        raise RuntimeError("Aucune mesure de stockage realisee.")

    volume_orders = summaries[0]["volume_orders"]
    out_dir = ensure_safe_output_dir(
        Path(args.output_dir) if args.output_dir else volume_output_dir(volume_orders)
    )
    write_csv(out_dir / "storage_details.csv", details, DETAIL_FIELDS)
    write_csv(out_dir / "storage_summary.csv", summaries, SUMMARY_FIELDS)
    write_json(out_dir / "storage_metadata.json", {
        "environment": get_environment_metadata(),
        "models_status": statuses,
        "caveat": (
            "MySQL InnoDB rapporte l'espace alloue non compresse (pages 16 KiB). "
            "MongoDB WiredTiger rapporte l'espace compresse sur disque (storageSize) "
            "et la taille logique BSON non compressee (size). "
            "Ne pas comparer directement total_bytes sans mentionner cette difference."
        ),
    })
    print(f"[EXPORT] {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
