"""Runner harmonise (protocole v2.0) pour comparer Q1-Q10 sur les 3 modeles.

Modeles supportes :
- mysql
- references (MongoDB modele references)
- embedded (MongoDB modele imbrique)

Caracteristiques :
- Memes parametres deterministes pour tous les modeles.
- Chronometrage harmonise en millisecondes (time.perf_counter_ns).
- Warm-ups et repetitions configurables.
- Verification de l'equivalence fonctionnelle Q1-Q8 lorsque >= 2 modeles sont actifs.
- Gestion stricte des erreurs sans jamais fabriquer de valeurs artificielles.
- Sauvegarde partielle garantie meme en cas d'interruption ou d'echec partiel.
- Ne modifie et n'ecrase jamais les CSV historiques v1.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from uuid import uuid4

import mysql.connector
from bson.decimal128 import Decimal128
from pymongo import MongoClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.benchmark_mysql import QUERIES as MYSQL_QUERIES  # noqa: E402
from benchmark.protocol import (  # noqa: E402
    ALL_TABLES,
    DEFAULT_REPETITIONS,
    DEFAULT_WARMUPS,
    EMBEDDED_COLLECTIONS,
    PROTOCOL_VERSION,
    QUERY_DESCRIPTIONS,
    ensure_safe_output_dir,
    get_environment_metadata,
    sanitize_error,
    select_common_parameters_mongo,
    select_common_parameters_mysql,
    serialize_params,
    summarize_durations,
    volume_output_dir,
    write_csv,
    write_json,
)
from common.mysql_config import get_mysql_config  # noqa: E402
from mongodb import queries_embedded as mongo_emb  # noqa: E402
from mongodb import queries_references as mongo_ref  # noqa: E402
from mongodb.config import get_mongo_config  # noqa: E402


RAW_FIELDS = [
    "run_id",
    "protocol_version",
    "sgbd",
    "model",
    "volume_orders",
    "cache_state",
    "index_scenario",
    "query_id",
    "query_description",
    "repetition",
    "duration_ms",
    "status",
    "row_count",
    "error",
    "params_json",
]

SUMMARY_FIELDS = [
    "run_id",
    "protocol_version",
    "sgbd",
    "model",
    "volume_orders",
    "cache_state",
    "index_scenario",
    "query_id",
    "query_description",
    "warmups",
    "repetitions_requested",
    "success_count",
    "error_count",
    "mean_ms",
    "median_ms",
    "std_dev_ms",
    "min_ms",
    "max_ms",
    "p95_ms",
    "p99_ms",
    "row_count",
    "params_json",
]


def _normalize_value(key: str, value: Any) -> Any:
    if isinstance(value, Decimal128):
        value = value.to_decimal()
    if key == "panier_moyen" and value is not None:
        value = Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return value


def _normalize_rows(rows: list[dict[str, Any]]) -> Counter:
    return Counter(
        tuple(sorted((k, _normalize_value(k, v)) for k, v in row.items()))
        for row in rows
    )


def _to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal128):
        return value.to_decimal()
    return Decimal(str(value))


def _mysql_query_params(query_id: str, params: dict[str, Any]) -> tuple | None:
    if query_id in {"Q1", "Q7"}:
        return (params["id_client"],)
    if query_id == "Q2":
        return (params["id_commande"],)
    if query_id == "Q3":
        return (params["date_debut"], params["date_fin"])
    return None


def _mongo_query_args(query_id: str, params: dict[str, Any]) -> tuple:
    if query_id in {"Q1", "Q7"}:
        return (params["id_client"],)
    if query_id == "Q2":
        return (params["id_commande"],)
    if query_id == "Q3":
        return (params["date_debut"], params["date_fin"])
    return ()


def execute_mysql_query(
    conn,
    query_id: str,
    params: dict[str, Any],
    return_rows: bool = False,
) -> tuple[float, int, list[dict[str, Any]] | None]:
    """Execute une requete MySQL avec perimetre harmonise et rollback pour Q9/Q10."""
    if query_id in MYSQL_QUERIES:
        cursor = conn.cursor(dictionary=return_rows)
        try:
            q_params = _mysql_query_params(query_id, params)
            start = time.perf_counter_ns()
            cursor.execute(MYSQL_QUERIES[query_id], q_params)
            rows = cursor.fetchall()
            end = time.perf_counter_ns()
            return (end - start) / 1_000_000, len(rows), (rows if return_rows else None)
        finally:
            cursor.close()

    if query_id == "Q9":
        cursor = conn.cursor()
        try:
            conn.start_transaction()
            start = time.perf_counter_ns()
            cursor.execute(
                "UPDATE commandes SET statut = %s WHERE id_commande = %s",
                (params["nouveau_statut"], params["id_commande"]),
            )
            affected = cursor.rowcount
            end = time.perf_counter_ns()
            if affected != 1:
                raise RuntimeError(f"Q9 MySQL: rowcount attendu=1, obtenu={affected}")
            conn.rollback()
            return (end - start) / 1_000_000, affected, None
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            cursor.close()

    if query_id == "Q10":
        cursor = conn.cursor()
        try:
            start = time.perf_counter_ns()
            conn.start_transaction()
            cursor.execute(
                "SELECT prix FROM produits WHERE id_produit = %s FOR UPDATE",
                (params["id_produit"],),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Q10 MySQL: produit introuvable")
            old_price = Decimal(str(row[0])).quantize(Decimal("0.01"))
            new_price = params["nouveau_prix"]
            if old_price == new_price:
                raise RuntimeError("Q10 MySQL: nouveau prix identique a l'ancien")
            cursor.execute(
                "UPDATE produits SET prix = %s WHERE id_produit = %s",
                (new_price, params["id_produit"]),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Q10 MySQL: echec UPDATE produits")
            cursor.execute(
                """
                INSERT INTO audit_prix (
                    id_produit, ancien_prix, nouveau_prix,
                    date_modification, utilisateur
                )
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP, %s)
                """,
                (params["id_produit"], old_price, new_price, "protocol_v2_benchmark"),
            )
            conn.rollback()
            end = time.perf_counter_ns()
            return (end - start) / 1_000_000, 1, None
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            cursor.close()

    raise ValueError(f"Requete inconnue : {query_id}")


def execute_mongo_query(
    db,
    module,
    query_id: str,
    params: dict[str, Any],
    return_rows: bool = False,
) -> tuple[float, int, list[dict[str, Any]] | None]:
    """Execute une requete MongoDB avec restauration hors chronometrage pour Q9/Q10."""
    num = int(query_id[1:])
    if num <= 8:
        fn = getattr(module, f"q{num}")
        args = _mongo_query_args(query_id, params)
        start = time.perf_counter_ns()
        result = fn(db, *args)
        if not isinstance(result, list):
            result = list(result)
        end = time.perf_counter_ns()
        return (end - start) / 1_000_000, len(result), (result if return_rows else None)

    if query_id == "Q9":
        filtre = {"_id": params["id_commande"]}
        try:
            start = time.perf_counter_ns()
            res = module.q9(db, params["id_commande"], params["nouveau_statut"])
            end = time.perf_counter_ns()
            if res["modified"] != 1:
                raise RuntimeError("Q9 MongoDB: aucune modification effectuee")
            return (end - start) / 1_000_000, 1, None
        finally:
            db.commandes.update_one(filtre, {"$set": {"statut": params["ancien_statut"]}})

    if query_id == "Q10":
        user = f"BENCH_V2_{uuid4().hex}"
        filtre = {"_id": params["id_produit"]}
        filtre_audit = {"id_produit": params["id_produit"], "utilisateur": user}
        try:
            start = time.perf_counter_ns()
            res = module.q10(db, params["id_produit"], params["nouveau_prix"], user)
            end = time.perf_counter_ns()
            if res["modified"] != 1:
                raise RuntimeError("Q10 MongoDB: aucune modification effectuee")
            return (end - start) / 1_000_000, 1, None
        finally:
            with db.client.start_session() as session:
                with session.start_transaction():
                    db.produits.update_one(
                        filtre,
                        {"$set": {"prix": Decimal128(params["ancien_prix"])}},
                        session=session,
                    )
                    db.audit_prix.delete_many(filtre_audit, session=session)

    raise ValueError(f"Requete inconnue : {query_id}")


def collect_mysql_counts(conn) -> dict[str, int]:
    cur = conn.cursor()
    try:
        counts = {}
        for table in ALL_TABLES:
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            counts[table] = int(cur.fetchone()[0])
        return counts
    finally:
        cur.close()


def collect_mysql_indexes(conn) -> dict[str, dict[str, list[str]]]:
    cur = conn.cursor()
    try:
        out: dict[str, dict[str, list[str]]] = {}
        for table in ALL_TABLES:
            cur.execute(f"SHOW INDEX FROM `{table}`")
            idx_map: dict[str, list[str]] = {}
            for row in cur.fetchall():
                idx_map.setdefault(row[2], []).append(row[4])
            out[table] = idx_map
        return out
    finally:
        cur.close()


def collect_mongo_counts(db, collections: list[str]) -> dict[str, int]:
    return {c: int(db[c].count_documents({})) for c in collections}


def collect_mongo_indexes(db, collections: list[str]) -> dict[str, dict[str, list[str]]]:
    out: dict[str, dict[str, list[str]]] = {}
    for c in collections:
        info = db[c].index_information()
        out[c] = {name: [k for k, _ in spec["key"]] for name, spec in info.items()}
    return out


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark harmonise Q1-Q10 (protocole v2.0)."
    )
    parser.add_argument(
        "--models",
        default="mysql,references,embedded",
        help="Modeles a executer separes par des virgules (mysql,references,embedded).",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="Nom de la base MySQL cible (defaut: MYSQL_DATABASE dans .env).",
    )
    parser.add_argument(
        "--db-references",
        default=None,
        help="Nom de la base MongoDB references (defaut: MONGO_DB_REFERENCES dans .env).",
    )
    parser.add_argument(
        "--db-embedded",
        default=None,
        help="Nom de la base MongoDB imbriquee (defaut: MONGO_DB_EMBEDDED dans .env).",
    )
    parser.add_argument(
        "--queries",
        default=",".join(f"Q{i}" for i in range(1, 11)),
        help="Liste des requetes a executer (defaut: Q1..Q10).",
    )
    parser.add_argument(
        "--warmups",
        type=int,
        default=DEFAULT_WARMUPS,
        help=f"Nombre de warm-ups par requete (defaut: {DEFAULT_WARMUPS}).",
    )
    parser.add_argument(
        "--repetitions",
        type=int,
        default=DEFAULT_REPETITIONS,
        help=f"Nombre de repetitions mesurees par requete (defaut: {DEFAULT_REPETITIONS}).",
    )
    parser.add_argument(
        "--cache-state",
        choices=["warm", "cold", "unspecified"],
        default="warm",
        help="Etat de cache declare pour la campagne (warm/cold/unspecified).",
    )
    parser.add_argument(
        "--index-scenario",
        default="default_indexes",
        help="Libelle du scenario d'index (ex: with_indexes, before_indexes).",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Dossier de sortie (defaut: benchmark/results/<volume>_orders/v2_harmonized).",
    )
    parser.add_argument(
        "--verify-equivalence",
        action="store_true",
        help="Verifie l'equivalence exacte des resultats Q1-Q8 entre modeles actifs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Verifie connexions, preconditons et parametres sans lancer le benchmark.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.warmups < 0:
        raise SystemExit("--warmups doit etre >= 0.")
    if args.repetitions < 1:
        raise SystemExit("--repetitions doit etre >= 1.")

    requested_models = [m.strip().lower() for m in args.models.split(",") if m.strip()]
    valid_models = {"mysql", "references", "embedded"}
    unknown = set(requested_models) - valid_models
    if unknown:
        raise SystemExit(f"Modeles invalides : {sorted(unknown)}")

    queries = [q.strip().upper() for q in args.queries.split(",") if q.strip()]
    for q in queries:
        if q not in QUERY_DESCRIPTIONS:
            raise SystemExit(f"Requete invalide : {q}")

    run_id = uuid4().hex[:12]
    metadata: dict[str, Any] = {
        "run_id": run_id,
        "environment": get_environment_metadata(),
        "requested_models": requested_models,
        "queries": queries,
        "warmups": args.warmups,
        "repetitions": args.repetitions,
        "cache_state": args.cache_state,
        "index_scenario": args.index_scenario,
        "timing_scope": {
            "Q1_to_Q8": "perf_counter_ns including full result materialization (fetchall/list)",
            "Q9": "atomic UPDATE single statement (MySQL rollback / MongoDB restore outside timer)",
            "Q10_mysql": "full transaction (BEGIN + SELECT FOR UPDATE + UPDATE + INSERT + ROLLBACK)",
            "Q10_mongo": "full session.with_transaction (find + update + find_last_audit + insert); restore outside timer",
        },
        "models_status": {},
        "record_counts": {},
        "indexes": {},
        "server_info": {},
        "equivalence_checks": {},
    }

    mysql_conn = None
    mongo_client = None
    mongo_cfg = None
    mongo_ref_db_name = None
    mongo_emb_db_name = None

    raw_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    out_dir: Path | None = None

    try:
        # --- Connexions et prechecks ---
        active_models: list[str] = []

        if "mysql" in requested_models:
            try:
                cfg = get_mysql_config(database=args.database, autocommit=True)
                mysql_conn = mysql.connector.connect(**cfg)
                cur = mysql_conn.cursor()
                cur.execute("SELECT DATABASE(), VERSION(), @@innodb_buffer_pool_size")
                db_name, version, bp_size = cur.fetchone()
                cur.close()
                counts = collect_mysql_counts(mysql_conn)
                if counts["commandes"] == 0:
                    raise RuntimeError(f"La base MySQL '{db_name}' ne contient aucune commande.")
                metadata["server_info"]["mysql"] = {
                    "database": db_name,
                    "version": version,
                    "innodb_buffer_pool_size_bytes": int(bp_size),
                }
                metadata["record_counts"]["mysql"] = counts
                metadata["indexes"]["mysql"] = collect_mysql_indexes(mysql_conn)
                metadata["models_status"]["mysql"] = {"status": "READY"}
                active_models.append("mysql")
                print(f"[OK] MySQL pret : {db_name} (v{version}, {counts['commandes']:,} commandes)")
            except Exception as err:
                msg = sanitize_error(err)
                metadata["models_status"]["mysql"] = {"status": "UNAVAILABLE", "reason": msg}
                print(f"[INDISPONIBLE] MySQL : {msg}")

        mongo_requested = [m for m in requested_models if m in {"references", "embedded"}]
        if mongo_requested:
            try:
                mongo_cfg = get_mongo_config()
                mongo_ref_db_name = args.db_references or mongo_cfg.db_references
                mongo_emb_db_name = args.db_embedded or mongo_cfg.db_embedded
                if mongo_ref_db_name == mongo_emb_db_name:
                    raise RuntimeError("--db-references et --db-embedded doivent designer deux bases distinctes.")
                mongo_client = MongoClient(mongo_cfg.uri, serverSelectionTimeoutMS=5000)
                mongo_client.admin.command("ping")
                info = mongo_client.server_info()
                hello = mongo_client.admin.command("hello")
                is_rs = bool(hello.get("setName"))
                metadata["server_info"]["mongodb"] = {
                    "version": info.get("version"),
                    "is_replica_set": is_rs,
                    "replica_set_name": hello.get("setName"),
                }
                for m in mongo_requested:
                    db_name = mongo_ref_db_name if m == "references" else mongo_emb_db_name
                    cols = ALL_TABLES if m == "references" else EMBEDDED_COLLECTIONS
                    db = mongo_client[db_name]
                    existing = set(db.list_collection_names())
                    if not set(cols).issubset(existing):
                        raise RuntimeError(f"Collections manquantes dans {db_name}")
                    counts = collect_mongo_counts(db, cols)
                    if counts["commandes"] == 0:
                        raise RuntimeError(f"La base MongoDB '{db_name}' ne contient aucune commande.")
                    metadata["record_counts"][m] = counts
                    metadata["indexes"][m] = collect_mongo_indexes(db, cols)
                    metadata["models_status"][m] = {"status": "READY", "database": db_name}
                    active_models.append(m)
                    print(f"[OK] MongoDB {m} pret : {db_name} ({counts['commandes']:,} commandes)")
            except Exception as err:
                msg = sanitize_error(err)
                for m in mongo_requested:
                    if m not in active_models:
                        metadata["models_status"][m] = {"status": "UNAVAILABLE", "reason": msg}
                        print(f"[INDISPONIBLE] MongoDB {m} : {msg}")

        if not active_models:
            raise RuntimeError("Aucun modele disponible pour executer le benchmark.")

        # Volume commun
        volumes = {
            m: metadata["record_counts"][m]["commandes"] for m in active_models
        }
        if len(set(volumes.values())) != 1:
            raise RuntimeError(f"Volumes incoherents entre modeles actifs : {volumes}")
        volume_orders = next(iter(volumes.values()))
        metadata["volume_orders"] = volume_orders

        # Selection des parametres deterministes communs
        if mysql_conn is not None and "mysql" in active_models:
            cur = mysql_conn.cursor()
            try:
                params = select_common_parameters_mysql(cur)
            finally:
                cur.close()
        else:
            params = select_common_parameters_mongo(mongo_client[mongo_ref_db_name])

        params_json = serialize_params(params)
        metadata["parameters"] = params_json

        out_dir = ensure_safe_output_dir(
            Path(args.output_dir) if args.output_dir else volume_output_dir(volume_orders)
        )
        print(f"\nRun ID         : {run_id}")
        print(f"Volume         : {volume_orders:,} commandes")
        print(f"Modeles actifs : {active_models}")
        print(f"Parametres     : {params_json}")
        print(f"Sortie         : {out_dir}")

        if args.dry_run:
            metadata["dry_run"] = True
            out_dir = None
            print("\n[DRY-RUN] Preconditions verifiees. Aucun benchmark execute.")
            return 0

        # --- Verification d'equivalence optionnelle ---
        if args.verify_equivalence and len(active_models) >= 2:
            print("\n=== VERIFICATION D'EQUIVALENCE (Q1-Q8) ===")
            for q in [q for q in queries if int(q[1:]) <= 8]:
                ref_rows = None
                ref_model = None
                results_map: dict[str, Counter] = {}
                for m in active_models:
                    if m == "mysql":
                        _, _, rows = execute_mysql_query(mysql_conn, q, params, return_rows=True)
                    elif m == "references":
                        _, _, rows = execute_mongo_query(
                            mongo_client[mongo_ref_db_name], mongo_ref, q, params, return_rows=True
                        )
                    else:
                        _, _, rows = execute_mongo_query(
                            mongo_client[mongo_emb_db_name], mongo_emb, q, params, return_rows=True
                        )
                    results_map[m] = _normalize_rows(rows or [])
                    if ref_rows is None:
                        ref_rows = results_map[m]
                        ref_model = m
                ok = all(norm == ref_rows for norm in results_map.values())
                metadata["equivalence_checks"][q] = {
                    "equal": ok,
                    "reference_model": ref_model,
                    "row_counts": {m: sum(c.values()) for m, c in results_map.items()},
                }
                print(f"  {q}: {'OK' if ok else 'ECART'}")

        # --- Execution des benchmarks ---
        total_errors = 0
        for m in active_models:
            sgbd = "MySQL" if m == "mysql" else "MongoDB"
            print(f"\n=== BENCHMARK {sgbd.upper()} / {m.upper()} ({volume_orders:,} commandes) ===")

            for q in queries:
                # Warm-ups (non comptabilises)
                warmup_error = None
                for _ in range(args.warmups):
                    try:
                        if m == "mysql":
                            execute_mysql_query(mysql_conn, q, params)
                        elif m == "references":
                            execute_mongo_query(mongo_client[mongo_ref_db_name], mongo_ref, q, params)
                        else:
                            execute_mongo_query(mongo_client[mongo_emb_db_name], mongo_emb, q, params)
                    except Exception as err:
                        warmup_error = sanitize_error(err)
                        print(f"  [{q}] ERREUR warm-up : {warmup_error}")
                        break

                durations_ok: list[float] = []
                row_count_seen: int | str = ""
                error_count = 0

                if warmup_error is not None:
                    # Enregistrer explicitement l'echec sans fabriquer de mesure.
                    for rep in range(1, args.repetitions + 1):
                        error_count += 1
                        total_errors += 1
                        raw_rows.append({
                            "run_id": run_id,
                            "protocol_version": PROTOCOL_VERSION,
                            "sgbd": sgbd,
                            "model": m,
                            "volume_orders": volume_orders,
                            "cache_state": args.cache_state,
                            "index_scenario": args.index_scenario,
                            "query_id": q,
                            "query_description": QUERY_DESCRIPTIONS[q],
                            "repetition": rep,
                            "duration_ms": "",
                            "status": "ERROR",
                            "row_count": "",
                            "error": f"warmup_failed: {warmup_error}",
                            "params_json": params_json,
                        })
                else:
                    for rep in range(1, args.repetitions + 1):
                        try:
                            if m == "mysql":
                                dur_ms, rc, _ = execute_mysql_query(mysql_conn, q, params)
                            elif m == "references":
                                dur_ms, rc, _ = execute_mongo_query(
                                    mongo_client[mongo_ref_db_name], mongo_ref, q, params
                                )
                            else:
                                dur_ms, rc, _ = execute_mongo_query(
                                    mongo_client[mongo_emb_db_name], mongo_emb, q, params
                                )
                            durations_ok.append(dur_ms)
                            row_count_seen = rc
                            raw_rows.append({
                                "run_id": run_id,
                                "protocol_version": PROTOCOL_VERSION,
                                "sgbd": sgbd,
                                "model": m,
                                "volume_orders": volume_orders,
                                "cache_state": args.cache_state,
                                "index_scenario": args.index_scenario,
                                "query_id": q,
                                "query_description": QUERY_DESCRIPTIONS[q],
                                "repetition": rep,
                                "duration_ms": round(dur_ms, 6),
                                "status": "SUCCESS",
                                "row_count": rc,
                                "error": "",
                                "params_json": params_json,
                            })
                        except Exception as err:
                            error_count += 1
                            total_errors += 1
                            raw_rows.append({
                                "run_id": run_id,
                                "protocol_version": PROTOCOL_VERSION,
                                "sgbd": sgbd,
                                "model": m,
                                "volume_orders": volume_orders,
                                "cache_state": args.cache_state,
                                "index_scenario": args.index_scenario,
                                "query_id": q,
                                "query_description": QUERY_DESCRIPTIONS[q],
                                "repetition": rep,
                                "duration_ms": "",
                                "status": "ERROR",
                                "row_count": "",
                                "error": sanitize_error(err),
                                "params_json": params_json,
                            })

                stats = summarize_durations(durations_ok)
                summary_rows.append({
                    "run_id": run_id,
                    "protocol_version": PROTOCOL_VERSION,
                    "sgbd": sgbd,
                    "model": m,
                    "volume_orders": volume_orders,
                    "cache_state": args.cache_state,
                    "index_scenario": args.index_scenario,
                    "query_id": q,
                    "query_description": QUERY_DESCRIPTIONS[q],
                    "warmups": args.warmups,
                    "repetitions_requested": args.repetitions,
                    "success_count": len(durations_ok),
                    "error_count": error_count,
                    "mean_ms": stats["mean_ms"] if durations_ok else "",
                    "median_ms": stats["median_ms"] if durations_ok else "",
                    "std_dev_ms": stats["std_dev_ms"] if durations_ok else "",
                    "min_ms": stats["min_ms"] if durations_ok else "",
                    "max_ms": stats["max_ms"] if durations_ok else "",
                    "p95_ms": stats["p95_ms"] if durations_ok else "",
                    "p99_ms": stats["p99_ms"] if durations_ok else "",
                    "row_count": row_count_seen,
                    "params_json": params_json,
                })

                if durations_ok:
                    print(
                        f"  [OK] {q:<3} | mean={stats['mean_ms']:>10.3f} ms | "
                        f"median={stats['median_ms']:>10.3f} ms | "
                        f"p95={stats['p95_ms']:>10.3f} ms | rows={row_count_seen}"
                    )
                else:
                    print(f"  [ERR] {q:<3} | 0/{args.repetitions} reussites")

        metadata["total_errors"] = total_errors
        print(f"\nBenchmark termine : {len(raw_rows)} executions, {total_errors} erreurs.")
        return 0 if total_errors == 0 else 2

    finally:
        if out_dir is not None and (raw_rows or summary_rows):
            write_csv(out_dir / "queries_raw.csv", raw_rows, RAW_FIELDS)
            write_csv(out_dir / "queries_summary.csv", summary_rows, SUMMARY_FIELDS)
            write_json(out_dir / "run_metadata.json", metadata)
            print(f"[EXPORT] {out_dir}")
        elif out_dir is not None:
            write_json(out_dir / "run_metadata.json", metadata)

        if mysql_conn is not None and mysql_conn.is_connected():
            if mysql_conn.in_transaction:
                mysql_conn.rollback()
            mysql_conn.close()
        if mongo_client is not None:
            mongo_client.close()


if __name__ == "__main__":
    raise SystemExit(main())
