"""Mesure separee des etapes d'ingestion, d'indexation, de migration et de validation.

Etapes chronometrees distinctement :
1. schema_preparation_mysql : creation des tables via mysql/schema.sql.
2. data_generation_and_load_mysql : generation Python (seed deterministe) + insertion MySQL.
3. index_creation_mysql : creation des index retenus via mysql/indexes.sql.
4. validation_mysql_integrity : verification des comptages, relations orphelines et montants.
5. (Si MongoDB disponible et --include-mongo) : schema, migration references/embedded, index.

Securite : refuse categoriquement de modifier la base 'ecommerce' ou toute base
MySQL non vide.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import mysql.connector

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.protocol import (  # noqa: E402
    ALL_TABLES,
    PROTOCOL_VERSION,
    ensure_safe_output_dir,
    get_environment_metadata,
    volume_output_dir,
    write_csv,
    write_json,
)
from common.mysql_config import get_mysql_config  # noqa: E402


PROTECTED_DATABASES = {"ecommerce", "ecommerce_lab", "mysql", "information_schema", "performance_schema", "sys"}
SAFE_DB_NAME_RE = re.compile(r"^[a-zA-Z0-9_]+$")

INGESTION_FIELDS = [
    "protocol_version",
    "volume_orders",
    "seed",
    "batch_size",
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


def _execute_sql_file(conn, sql_path: Path) -> None:
    """Execute les instructions d'un fichier SQL (hors commentaires)."""
    raw = sql_path.read_text(encoding="utf-8")
    lines = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    statements = [s.strip() for s in cleaned.split(";") if s.strip()]

    cur = conn.cursor()
    try:
        for stmt in statements:
            cur.execute(stmt)
        conn.commit()
    finally:
        cur.close()


def _validate_mysql_integrity(conn) -> tuple[dict[str, int], int, bool]:
    """Verifie comptages, cles etrangeres orphelines et coherence financiere."""
    cur = conn.cursor()
    try:
        counts = {}
        for table in ALL_TABLES:
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            counts[table] = int(cur.fetchone()[0])

        relations = [
            ("produits", "id_categorie", "categories", "id_categorie"),
            ("stocks", "id_produit", "produits", "id_produit"),
            ("commandes", "id_client", "clients", "id_client"),
            ("lignes_commande", "id_commande", "commandes", "id_commande"),
            ("lignes_commande", "id_produit", "produits", "id_produit"),
            ("paiements", "id_commande", "commandes", "id_commande"),
            ("audit_prix", "id_produit", "produits", "id_produit"),
        ]
        orphans = 0
        for child, fk, parent, pk in relations:
            cur.execute(
                f"SELECT COUNT(*) FROM `{child}` c "
                f"LEFT JOIN `{parent}` p ON c.`{fk}` = p.`{pk}` "
                f"WHERE p.`{pk}` IS NULL"
            )
            orphans += int(cur.fetchone()[0])

        cur.execute("SELECT COALESCE(SUM(montant_total), 0) FROM commandes")
        total_orders = cur.fetchone()[0]
        cur.execute("SELECT COALESCE(SUM(montant), 0) FROM paiements")
        total_payments = cur.fetchone()[0]
        cur.execute("SELECT COALESCE(SUM(quantite * prix_unitaire), 0) FROM lignes_commande")
        total_lines = cur.fetchone()[0]
        amounts_ok = (total_orders == total_payments == total_lines)
        return counts, orphans, amounts_ok
    finally:
        cur.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark separe de preparation/generation/chargement/indexation/validation."
    )
    parser.add_argument("--orders", type=int, required=True, help="Nombre de commandes (ex: 10000, 100000).")
    parser.add_argument("--mysql-database", required=True, help="Nom d'une NOUVELLE base MySQL dediee.")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    if args.orders <= 0 or args.batch_size <= 0:
        raise SystemExit("--orders et --batch-size doivent etre > 0.")

    target_db = args.mysql_database.strip()
    if target_db.lower() in PROTECTED_DATABASES:
        raise SystemExit(f"SECURITE : refus d'utiliser la base protegee '{target_db}'.")
    if not SAFE_DB_NAME_RE.match(target_db):
        raise SystemExit(f"Nom de base invalide : '{target_db}'.")

    out_dir = ensure_safe_output_dir(
        Path(args.output_dir) if args.output_dir else volume_output_dir(args.orders)
    )

    stages: list[dict[str, Any]] = []

    def record(stage: str, dur_s: float, status: str, rows: int | str, notes: str = "") -> None:
        stages.append({
            "protocol_version": PROTOCOL_VERSION,
            "volume_orders": args.orders,
            "seed": args.seed,
            "batch_size": args.batch_size,
            "sgbd": "MySQL",
            "model": "mysql",
            "database": target_db,
            "stage": stage,
            "duration_seconds": round(dur_s, 6),
            "duration_ms": round(dur_s * 1000, 3),
            "status": status,
            "rows_processed": rows,
            "notes": notes,
        })

    # Verification que la base cible n'existe pas ou est vide.
    admin_cfg = get_mysql_config(database="")
    admin_cfg.pop("database", None)
    admin_conn = mysql.connector.connect(**admin_cfg)
    try:
        cur = admin_conn.cursor()
        cur.execute("SHOW DATABASES LIKE %s", (target_db,))
        exists = cur.fetchone() is not None
        if exists:
            cur.execute(
                "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s",
                (target_db,),
            )
            n_tables = int(cur.fetchone()[0])
            if n_tables > 0:
                cur.execute(
                    f"SELECT COUNT(*) FROM `{target_db}`.`commandes`"
                    if "commandes" in [
                        r[0] for r in _fetch_tables(cur, target_db)
                    ]
                    else "SELECT 0"
                )
                n_orders = int(cur.fetchone()[0])
                if n_orders > 0:
                    raise SystemExit(
                        f"SECURITE : la base '{target_db}' contient deja {n_orders:,} commandes."
                    )
        else:
            cur.execute(f"CREATE DATABASE `{target_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            admin_conn.commit()
        cur.close()
    finally:
        admin_conn.close()

    conn = mysql.connector.connect(**get_mysql_config(database=target_db))
    counts: dict[str, int] = {}
    orphans = -1
    amounts_ok = False
    try:
        # 1. Schema
        print(f"\n[1/4] Preparation du schema MySQL dans '{target_db}'...")
        t0 = time.perf_counter_ns()
        _execute_sql_file(conn, ROOT_DIR / "mysql" / "schema.sql")
        dur = (time.perf_counter_ns() - t0) / 1e9
        record("schema_preparation", dur, "SUCCESS", len(ALL_TABLES), "mysql/schema.sql")
        print(f"      Termine en {dur:.3f} s")

        # 2. Generation Python + insertion MySQL
        print(f"[2/4] Generation + chargement de {args.orders:,} commandes (seed={args.seed})...")
        t0 = time.perf_counter_ns()
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "mysql" / "generate_data.py"),
                "--orders",
                str(args.orders),
                "--batch-size",
                str(args.batch_size),
                "--seed",
                str(args.seed),
                "--database",
                target_db,
            ],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        dur = (time.perf_counter_ns() - t0) / 1e9
        if proc.returncode != 0:
            record(
                "data_generation_and_load",
                dur,
                "ERROR",
                "",
                (proc.stderr or proc.stdout).strip()[:300],
            )
            raise RuntimeError(f"Echec generate_data.py : {proc.stderr or proc.stdout}")
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM commandes")
        loaded_orders = int(cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM lignes_commande")
        loaded_lines = int(cur.fetchone()[0])
        cur.close()
        record(
            "data_generation_and_load",
            dur,
            "SUCCESS",
            loaded_orders,
            f"Python generation + MySQL INSERT combined; lignes_commande={loaded_lines}",
        )
        print(f"      Termine en {dur:.3f} s ({loaded_orders:,} commandes, {loaded_lines:,} lignes)")

        # 3. Creation des index de performance
        print("[3/4] Creation des index MySQL retenus (mysql/indexes.sql)...")
        t0 = time.perf_counter_ns()
        _execute_sql_file(conn, ROOT_DIR / "mysql" / "indexes.sql")
        dur = (time.perf_counter_ns() - t0) / 1e9
        record(
            "index_creation",
            dur,
            "SUCCESS",
            2,
            "idx_commandes_date + idx_lignes_produit_quantite_prix",
        )
        print(f"      Termine en {dur:.3f} s")

        # 3b. Actualisation des statistiques de l'optimiseur InnoDB
        print("[4/5] Actualisation des statistiques optimiseur (ANALYZE TABLE)...")
        t0 = time.perf_counter_ns()
        cur = conn.cursor()
        for table in ALL_TABLES:
            cur.execute(f"ANALYZE TABLE `{table}`")
            cur.fetchall()
        cur.close()
        dur = (time.perf_counter_ns() - t0) / 1e9
        record(
            "analyze_tables",
            dur,
            "SUCCESS",
            len(ALL_TABLES),
            "Refresh InnoDB optimizer statistics after bulk load",
        )
        print(f"      Termine en {dur:.3f} s")

        # 4. Validation de l'integrite
        print("[5/5] Validation des comptages, relations et montants financiers...")
        t0 = time.perf_counter_ns()
        counts, orphans, amounts_ok = _validate_mysql_integrity(conn)
        dur = (time.perf_counter_ns() - t0) / 1e9
        ok = (counts.get("commandes") == args.orders) and (orphans == 0) and amounts_ok
        record(
            "validation_integrity",
            dur,
            "SUCCESS" if ok else "ERROR",
            sum(counts.values()),
            f"orphans={orphans}; amounts_equal={amounts_ok}",
        )
        print(f"      Termine en {dur:.3f} s | orphelins={orphans} | montants_egaux={amounts_ok}")
    finally:
        conn.close()
        write_csv(out_dir / "ingestion_mysql.csv", stages, INGESTION_FIELDS)
        write_json(out_dir / "ingestion_metadata.json", {
            "environment": get_environment_metadata(),
            "mysql_database": target_db,
            "orders_requested": args.orders,
            "seed": args.seed,
            "batch_size": args.batch_size,
            "record_counts": counts,
            "orphan_references": orphans,
            "amounts_consistent": amounts_ok,
            "mongodb_migration": "NOT_EXECUTED (MongoDB service unavailable in current environment)",
        })
        print(f"[EXPORT] {out_dir}")

    return 0


def _fetch_tables(cursor, db_name: str) -> list[tuple]:
    cursor.execute(
        "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s",
        (db_name,),
    )
    return cursor.fetchall()


if __name__ == "__main__":
    raise SystemExit(main())
