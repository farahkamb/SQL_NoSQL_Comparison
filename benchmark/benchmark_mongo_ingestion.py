"""Mesure separee de la preparation, migration, indexation et validation MongoDB (v2.0).

Etapes chronometrees distinctement :
1. schema_references : creation des collections et validateurs JSON Schema (references).
2. schema_embedded : creation des collections et validateurs JSON Schema (embedded).
3. migration_references : extraction MySQL + insertion MongoDB modele references.
4. migration_embedded : extraction MySQL + jointures Python + insertion modele imbrique.
5. preliminary_count_verification : comptage preliminaire apres migration.
6. index_creation_references : creation des index de performance (references).
7. index_creation_embedded : creation des index de performance (embedded).
8. validation_integrity : validation document par document, relations et sommes financieres.

Securite : refuse d'ecraser une base MongoDB contenant deja des documents.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.protocol import (  # noqa: E402
    PROTOCOL_VERSION,
    ensure_safe_output_dir,
    get_environment_metadata,
    volume_output_dir,
    write_csv,
    write_json,
)
from mongodb.config import get_mongo_config  # noqa: E402
from mongodb.indexes import INDEXES_EMBEDDED, INDEXES_REFERENCES, create_indexes  # noqa: E402


FIELDS = [
    "protocol_version",
    "volume_orders",
    "mysql_database",
    "sgbd",
    "model",
    "database",
    "stage",
    "duration_seconds",
    "duration_ms",
    "status",
    "rows_processed",
    "notes",
]


def _run_py(args_list: list[str], label: str) -> float:
    t0 = time.perf_counter_ns()
    proc = subprocess.run(
        [sys.executable, *args_list],
        capture_output=True,
        text=True,
        cwd=str(ROOT_DIR),
    )
    dur = (time.perf_counter_ns() - t0) / 1e9
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip()[-600:]
        raise RuntimeError(f"Echec etape '{label}' (code={proc.returncode}): {tail}")
    return dur


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingestion, migration et validation MongoDB v2.0.")
    parser.add_argument("--orders", type=int, required=True, help="Volume attendu (10000, 100000, 1000000).")
    parser.add_argument("--mysql-database", required=True, help="Base MySQL source.")
    parser.add_argument("--db-references", required=True, help="Base MongoDB references cible (vide).")
    parser.add_argument("--db-embedded", required=True, help="Base MongoDB imbriquee cible (vide).")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--skip-full-validation", action="store_true", help="Ignore validate_data.py complet (reserve au diagnostic).")
    args = parser.parse_args()

    if args.db_references == args.db_embedded:
        raise SystemExit("--db-references et --db-embedded doivent etre distinctes.")

    out_dir = ensure_safe_output_dir(
        Path(args.output_dir) if args.output_dir else volume_output_dir(args.orders)
    )

    mcfg = get_mongo_config()
    with MongoClient(mcfg.uri, serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        for db_name in (args.db_references, args.db_embedded):
            db = client[db_name]
            for col in db.list_collection_names():
                if db[col].find_one({}, {"_id": 1}) is not None:
                    raise SystemExit(
                        f"SECURITE : la base MongoDB '{db_name}.{col}' contient deja des donnees."
                    )

    rows: list[dict[str, Any]] = []

    def add_row(model: str, db_name: str, stage: str, dur_s: float, status: str, n: int | str, notes: str = "") -> None:
        rows.append({
            "protocol_version": PROTOCOL_VERSION,
            "volume_orders": args.orders,
            "mysql_database": args.mysql_database,
            "sgbd": "MongoDB",
            "model": model,
            "database": db_name,
            "stage": stage,
            "duration_seconds": round(dur_s, 6),
            "duration_ms": round(dur_s * 1000, 3),
            "status": status,
            "rows_processed": n,
            "notes": notes,
        })

    mig_metrics_path = out_dir / "mongodb_migration_metrics.json"
    val_report_path = out_dir / "mongodb_validation_report.json"

    try:
        # 1. Schemas
        print(f"[1/6] Schema MongoDB references -> {args.db_references}")
        d = _run_py([str(ROOT_DIR / "mongodb" / "schema_references.py"), "--database", args.db_references], "schema_references")
        add_row("references", args.db_references, "schema_preparation", d, "SUCCESS", 8, "mongodb/schema_references.py")
        print(f"      {d:.3f} s")

        print(f"[2/6] Schema MongoDB embedded -> {args.db_embedded}")
        d = _run_py([str(ROOT_DIR / "mongodb" / "schema_embedded.py"), "--database", args.db_embedded], "schema_embedded")
        add_row("embedded", args.db_embedded, "schema_preparation", d, "SUCCESS", 5, "mongodb/schema_embedded.py")
        print(f"      {d:.3f} s")

        # 2. Migration MySQL -> MongoDB (references + embedded)
        print(f"[3/6] Migration {args.mysql_database} -> {args.db_references} & {args.db_embedded} (batch={args.batch_size})")
        mig_total_s = _run_py([
            str(ROOT_DIR / "migration" / "mysql_to_mongodb.py"),
            "--mysql-database", args.mysql_database,
            "--db-references", args.db_references,
            "--db-embedded", args.db_embedded,
            "--batch-size", str(args.batch_size),
            "--metrics-json", str(mig_metrics_path),
        ], "mysql_to_mongodb")
        mig_data = json.loads(mig_metrics_path.read_text(encoding="utf-8"))
        total_source = sum(mig_data["source_counts"].values())
        add_row(
            "references",
            args.db_references,
            "migration_from_mysql",
            mig_data["durations_seconds"]["references_migration"],
            "SUCCESS",
            total_source,
            f"batch_size={args.batch_size}",
        )
        add_row(
            "embedded",
            args.db_embedded,
            "migration_from_mysql",
            mig_data["durations_seconds"]["embedded_migration"],
            "SUCCESS",
            total_source,
            f"batch_size={args.batch_size} (includes Python joins & BSON embedding)",
        )
        add_row(
            "both",
            f"{args.db_references}+{args.db_embedded}",
            "preliminary_count_verification",
            mig_data["durations_seconds"]["preliminary_count_verification"],
            "SUCCESS",
            mig_data["source_counts"]["commandes"],
            f"total_migration_wall_s={round(mig_total_s, 3)}",
        )
        print(
            f"      ref={mig_data['durations_seconds']['references_migration']:.3f} s | "
            f"emb={mig_data['durations_seconds']['embedded_migration']:.3f} s | "
            f"total={mig_total_s:.3f} s"
        )

        # 3. Creation des index (separee pour references et embedded)
        with MongoClient(mcfg.uri, serverSelectionTimeoutMS=5000) as client:
            print(f"[4/6] Index de performance references -> {args.db_references}")
            t0 = time.perf_counter_ns()
            create_indexes(client[args.db_references], INDEXES_REFERENCES)
            d_ref_idx = (time.perf_counter_ns() - t0) / 1e9
            add_row("references", args.db_references, "index_creation", d_ref_idx, "SUCCESS", len(INDEXES_REFERENCES), "INDEXES_REFERENCES")
            print(f"      {d_ref_idx:.3f} s")

            print(f"[5/6] Index de performance embedded -> {args.db_embedded}")
            t0 = time.perf_counter_ns()
            create_indexes(client[args.db_embedded], INDEXES_EMBEDDED)
            d_emb_idx = (time.perf_counter_ns() - t0) / 1e9
            add_row("embedded", args.db_embedded, "index_creation", d_emb_idx, "SUCCESS", len(INDEXES_EMBEDDED), "INDEXES_EMBEDDED")
            print(f"      {d_emb_idx:.3f} s")

        # 4. Validation complete document par document + relations + montants
        if not args.skip_full_validation:
            print(f"[6/6] Validation integrale MySQL vs references vs embedded...")
            d_val = _run_py([
                str(ROOT_DIR / "migration" / "validate_data.py"),
                "--mysql-database", args.mysql_database,
                "--db-references", args.db_references,
                "--db-embedded", args.db_embedded,
                "--batch-size", str(args.batch_size),
                "--output-json", str(val_report_path),
            ], "validate_data")
            val_data = json.loads(val_report_path.read_text(encoding="utf-8"))
            add_row(
                "both",
                f"{args.db_references}+{args.db_embedded}",
                "validation_integrity",
                d_val,
                "SUCCESS" if val_data["all_passed"] else "ERROR",
                total_source,
                json.dumps(val_data["error_counts"]),
            )
            print(f"      {d_val:.3f} s | all_passed={val_data['all_passed']}")
        else:
            print("[6/6] Validation integrale ignoree (--skip-full-validation).")

    finally:
        write_csv(out_dir / "ingestion_mongodb.csv", rows, FIELDS)
        write_json(out_dir / "ingestion_mongodb_metadata.json", {
            "environment": get_environment_metadata(),
            "mysql_database": args.mysql_database,
            "db_references": args.db_references,
            "db_embedded": args.db_embedded,
            "orders_requested": args.orders,
            "batch_size": args.batch_size,
        })
        print(f"[EXPORT] {out_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
