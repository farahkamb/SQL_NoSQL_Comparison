"""Service de tests de charge controles, stockage live et recommandations argumentees."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

import psutil

from app.config import ensure_repo_on_sys_path
from app.services.db_manager import (
    get_mongo_client,
    get_mysql_connection,
    resolve_dataset,
    sanitize_error_message,
)
from app.services.queries_service import execute_single_query, get_default_params
from app.services.repository import DataRepository

ensure_repo_on_sys_path()

from benchmark.protocol import summarize_durations  # noqa: E402


def get_live_storage(dataset: str = "10k") -> dict[str, Any]:
    """Mesure l'espace disque reel actuel dans MySQL et MongoDB."""
    ds = resolve_dataset(dataset)
    results: dict[str, Any] = {}

    # MySQL InnoDB
    try:
        conn = get_mysql_connection(str(ds["mysql_db"]), autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                SELECT TABLE_NAME,
                       ROUND(DATA_LENGTH / (1024 * 1024), 3) AS data_mib,
                       ROUND(INDEX_LENGTH / (1024 * 1024), 3) AS index_mib,
                       ROUND((DATA_LENGTH + INDEX_LENGTH) / (1024 * 1024), 3) AS total_mib,
                       TABLE_ROWS AS approx_rows
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = %s
                ORDER BY (DATA_LENGTH + INDEX_LENGTH) DESC
                """,
                (ds["mysql_db"],),
            )
            rows = cur.fetchall()
            data_mib = sum(float(r["data_mib"] or 0) for r in rows)
            idx_mib = sum(float(r["index_mib"] or 0) for r in rows)
            results["mysql"] = {
                "database": ds["mysql_db"],
                "engine": "InnoDB (non compressé)",
                "data_mib": round(data_mib, 2),
                "index_mib": round(idx_mib, 2),
                "total_disk_mib": round(data_mib + idx_mib, 2),
                "logical_size_mib": None,
                "details": [
                    {
                        "name": r["TABLE_NAME"],
                        "data_mib": float(r["data_mib"] or 0),
                        "index_mib": float(r["index_mib"] or 0),
                        "total_disk_mib": float(r["total_mib"] or 0),
                        "logical_size_mib": None,
                    }
                    for r in rows
                ],
                "error": None,
            }
        finally:
            cur.close()
            conn.close()
    except Exception as exc:
        results["mysql"] = {"database": ds["mysql_db"], "error": sanitize_error_message(exc)}

    # MongoDB references & embedded
    client = get_mongo_client()
    for model_key, db_key in (("references", "references_db"), ("embedded", "embedded_db")):
        db_name = str(ds[db_key])
        try:
            db = client[db_name]
            stats = db.command("dbStats", scale=1024 * 1024)
            details = []
            for cname in sorted(db.list_collection_names()):
                cstats = db.command("collStats", cname, scale=1024 * 1024)
                st_mib = float(cstats.get("storageSize", 0))
                ix_mib = float(cstats.get("totalIndexSize", 0))
                lg_mib = float(cstats.get("size", 0))
                details.append({
                    "name": cname,
                    "data_mib": round(st_mib, 3),
                    "index_mib": round(ix_mib, 3),
                    "total_disk_mib": round(st_mib + ix_mib, 3),
                    "logical_size_mib": round(lg_mib, 3),
                })
            data_mib = float(stats.get("storageSize", 0))
            idx_mib = float(stats.get("indexSize", 0))
            results[model_key] = {
                "database": db_name,
                "engine": "WiredTiger (compression Snappy)",
                "data_mib": round(data_mib, 2),
                "index_mib": round(idx_mib, 2),
                "total_disk_mib": round(data_mib + idx_mib, 2),
                "logical_size_mib": round(float(stats.get("dataSize", 0)), 2),
                "details": sorted(details, key=lambda d: d["total_disk_mib"], reverse=True),
                "error": None,
            }
        except Exception as exc:
            results[model_key] = {"database": db_name, "error": sanitize_error_message(exc)}

    return {
        "dataset": ds["key"],
        "volume_orders": ds["volume_orders"],
        "storage_caveat": (
            "MySQL InnoDB rapporte l'espace alloué non compressé (sans taille logique équivalente). "
            "MongoDB WiredTiger rapporte l'espace physique compressé (Snappy) et la taille logique BSON."
        ),
        "models": results,
    }


class LoadTestManager:
    """Execute un benchmark controle en tache de fond sans ecraser les CSV historiques."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._t0: float | None = None
        self._state: dict[str, Any] = {
            "status": "idle",
            "dataset": None,
            "volume_orders": None,
            "models": [],
            "queries": [],
            "warmups": 0,
            "repetitions": 0,
            "current_model": None,
            "current_query": None,
            "completed_executions": 0,
            "total_executions": 0,
            "error_count": 0,
            "progress_percent": 0.0,
            "elapsed_seconds": 0.0,
            "host_ram_used_pct": None,
            "host_cpu_pct": None,
            "started_at": None,
            "finished_at": None,
            "results": [],
            "errors": [],
        }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self._state)
            snap["results"] = list(self._state["results"])
            snap["errors"] = list(self._state["errors"])
            if self._state["status"] == "running" and self._t0 is not None:
                snap["elapsed_seconds"] = round(time.perf_counter() - self._t0, 2)
                snap["host_ram_used_pct"] = round(psutil.virtual_memory().percent, 1)
                snap["host_cpu_pct"] = round(psutil.cpu_percent(interval=None), 1)
            return snap

    def start(
        self,
        dataset: str,
        models: list[str],
        queries: list[str],
        warmups: int = 1,
        repetitions: int = 5,
        confirm_large: bool = False,
    ) -> dict[str, Any]:
        ds_key = (dataset or "10k").strip().lower()
        if ds_key in ("5m", "5000000"):
            raise ValueError(
                "Le volume 5M commandes n'est pas present localement : il est marque comme possibilite experimentale non acquise."
            )
        ds = resolve_dataset(ds_key)
        if ds["volume_orders"] >= 1_000_000 and not confirm_large:
            raise PermissionError(
                "Confirmation explicite requise avant de lancer un test sur 1 000 000 commandes (confirm_large=true)."
            )

        norm_models = [m.lower() for m in models if m.lower() in ("mysql", "references", "embedded")]
        norm_queries = [q.upper() for q in queries if q.upper() in {f"Q{i}" for i in range(1, 9)}]
        if not norm_models:
            raise ValueError("Selectionnez au moins un modele (mysql, references, embedded).")
        if not norm_queries:
            raise ValueError("Selectionnez au moins une requete de lecture (Q1 a Q8) pour le test de charge.")

        warmups = max(0, min(int(warmups), 5))
        repetitions = max(1, min(int(repetitions), 30))
        total_execs = len(norm_models) * len(norm_queries) * repetitions

        # Eviter toute execution simultanee avec une migration
        from app.services.migration_service import migration_manager
        if migration_manager.get_status()["status"] == "running":
            raise RuntimeError(
                "Une migration est actuellement en cours. Attendez sa fin avant de lancer un test de charge."
            )

        with self._lock:
            if self._state["status"] == "running":
                raise RuntimeError("Un test de charge est deja en cours.")
            psutil.cpu_percent(interval=None)
            self._t0 = time.perf_counter()
            self._state = {
                "status": "running",
                "dataset": ds["key"],
                "volume_orders": ds["volume_orders"],
                "models": norm_models,
                "queries": norm_queries,
                "warmups": warmups,
                "repetitions": repetitions,
                "current_model": None,
                "current_query": None,
                "completed_executions": 0,
                "total_executions": total_execs,
                "error_count": 0,
                "progress_percent": 0.0,
                "elapsed_seconds": 0.0,
                "host_ram_used_pct": round(psutil.virtual_memory().percent, 1),
                "host_cpu_pct": 0.0,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "results": [],
                "errors": [],
            }

        self._thread = threading.Thread(
            target=self._worker,
            args=(ds["key"], ds["volume_orders"], norm_models, norm_queries, warmups, repetitions),
            daemon=True,
        )
        self._thread.start()
        return self.get_status()

    def _worker(
        self,
        ds_key: str,
        volume_orders: int,
        models: list[str],
        queries: list[str],
        warmups: int,
        repetitions: int,
    ) -> None:
        try:
            params = get_default_params(ds_key)
            for qid in queries:
                for m in models:
                    with self._lock:
                        self._state["current_model"] = m
                        self._state["current_query"] = qid
                    # Warm-ups (non comptabilises)
                    for _ in range(warmups):
                        execute_single_query(qid, m, ds_key, params)

                    durations: list[float] = []
                    err_count = 0
                    row_count = 0
                    for _ in range(repetitions):
                        res = execute_single_query(qid, m, ds_key, params)
                        if res["error"] is None and res["duration_ms"] is not None:
                            durations.append(float(res["duration_ms"]))
                            row_count = res["row_count"]
                        else:
                            err_count += 1
                            with self._lock:
                                self._state["error_count"] += 1
                                self._state["errors"].append(f"{m}/{qid}: {res['error']}")
                        with self._lock:
                            self._state["completed_executions"] += 1
                            tot = max(1, self._state["total_executions"])
                            self._state["progress_percent"] = round(
                                (self._state["completed_executions"] / tot) * 100.0, 1
                            )
                            self._state["elapsed_seconds"] = round(time.perf_counter() - (self._t0 or time.perf_counter()), 2)

                    stats = summarize_durations(durations)
                    with self._lock:
                        self._state["results"].append({
                            "query_id": qid,
                            "model": m,
                            "volume_orders": volume_orders,
                            "executions": repetitions,
                            "success_count": len(durations),
                            "error_count": err_count,
                            "row_count": row_count,
                            "mean_ms": stats.get("mean_ms"),
                            "median_ms": stats.get("median_ms"),
                            "std_dev_ms": stats.get("std_dev_ms"),
                            "min_ms": stats.get("min_ms"),
                            "max_ms": stats.get("max_ms"),
                            "p95_ms": stats.get("p95_ms"),
                            "p99_ms": stats.get("p99_ms"),
                        })

            with self._lock:
                self._state["status"] = "completed"
                self._state["progress_percent"] = 100.0
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                self._state["elapsed_seconds"] = round(time.perf_counter() - (self._t0 or time.perf_counter()), 2)
        except Exception as exc:
            with self._lock:
                self._state["status"] = "failed"
                self._state["finished_at"] = datetime.now(timezone.utc).isoformat()
                self._state["errors"].append(sanitize_error_message(exc))


loadtest_manager = LoadTestManager()


def compute_recommendations(repo: DataRepository) -> dict[str, Any]:
    """Calcule des recommandations argumentees strictement fondees sur les mesures v2.0."""
    metrics_1m = [m for m in repo.query_metrics if m.volume_orders == 1_000_000 and m.mean_ms is not None]
    storage_1m = {s.model: s for s in repo.storage_summary if s.volume_orders == 1_000_000}

    def _category_winner(query_ids: list[str]) -> dict[str, Any]:
        totals: dict[str, float] = {"mysql": 0.0, "references": 0.0, "embedded": 0.0}
        counts: dict[str, int] = {"mysql": 0, "references": 0, "embedded": 0}
        details: list[dict[str, Any]] = []
        for qid in query_ids:
            row_map = {m.model: m.mean_ms for m in metrics_1m if m.query_id == qid and m.mean_ms is not None}
            if len(row_map) == 3:
                win = min(row_map, key=row_map.get)
                details.append({"query_id": qid, "winner": win, "timings_ms": {k: round(v, 2) for k, v in row_map.items()}})
                for k, v in row_map.items():
                    totals[k] += v
                    counts[k] += 1
        avg_totals = {k: round(totals[k] / counts[k], 2) for k in totals if counts[k] > 0}
        overall = min(avg_totals, key=avg_totals.get) if avg_totals else None
        return {"winner": overall, "avg_mean_ms": avg_totals, "per_query": details}

    reads = _category_winner(["Q1", "Q3"])
    joins = _category_winner(["Q2", "Q7", "Q8"])
    aggs = _category_winner(["Q4", "Q5", "Q6"])
    writes = _category_winner(["Q9", "Q10"])

    disk_ranking = sorted(
        [
            {
                "model": k,
                "total_disk_mib": v.total_mib,
                "logical_size_mib": v.logical_mib,
            }
            for k, v in storage_1m.items()
        ],
        key=lambda x: x["total_disk_mib"],
    )
    disk_winner = disk_ranking[0]["model"] if disk_ranking else None

    # Ratio de croissance moyen 10k -> 1M (hors Q4 embedded anomalie cache thrashing signalee)
    scaling_10k_1m: dict[str, list[float]] = {"mysql": [], "references": [], "embedded": []}
    for qid in ("Q1", "Q2", "Q3", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10"):
        for mod in ("mysql", "references", "embedded"):
            m10 = next((m.mean_ms for m in repo.query_metrics if m.volume_orders == 10_000 and m.model == mod and m.query_id == qid and m.mean_ms), None)
            m1m = next((m.mean_ms for m in repo.query_metrics if m.volume_orders == 1_000_000 and m.model == mod and m.query_id == qid and m.mean_ms), None)
            if m10 and m1m and m10 > 0:
                scaling_10k_1m[mod].append(m1m / m10)
    avg_scaling = {
        mod: round(sum(vals) / len(vals), 2)
        for mod, vals in scaling_10k_1m.items()
        if vals
    }
    scaling_winner = min(avg_scaling, key=avg_scaling.get) if avg_scaling else None

    q4_emb = next((m for m in metrics_1m if m.model == "embedded" and m.query_id == "Q4"), None)

    return {
        "source": "Résultats expérimentaux réels v2.0 (10k, 100k et 1M commandes)",
        "categories": {
            "simple_reads": {"label": "Lectures simples (Q1, Q3)", **reads},
            "joins": {"label": "Jointures / accès complets (Q2, Q7, Q8)", **joins},
            "aggregations": {"label": "Agrégations analytiques (Q4, Q5, Q6)", **aggs},
            "writes": {"label": "Écritures & transactions (Q9, Q10)", **writes},
            "disk_usage": {"label": "Espace disque physique à 1M", "winner": disk_winner, "ranking": disk_ranking},
            "scaling": {"label": "Robustesse à la montée en charge (ratio moyen 10k→1M, hors Q4 emb.)", "winner": scaling_winner, "avg_ratio": avg_scaling},
        },
        "decision_matrix": [
            {
                "choice": "mysql",
                "title": "Conserver MySQL (InnoDB)",
                "summary": "Idéal pour la cohérence relationnelle stricte, les agrégations financières multi-tables et les écritures transactionnelles ACID prévisibles.",
                "evidence": [
                    "Gère efficacement Q4, Q5, Q6 et Q8 sans dénormalisation ni risque de cache thrashing lié aux gros documents.",
                    "Contraintes d'intégrité natives (FK, UNIQUE, DECIMAL) garanties au niveau moteur.",
                ],
                "limits": [
                    f"Stockage physique alloué non compressé à 1M : {storage_1m['mysql'].total_mib:.2f} MiB." if "mysql" in storage_1m else "Stockage non compressé.",
                ],
            },
            {
                "choice": "references",
                "title": "Choisir MongoDB Références",
                "summary": "Bon compromis entre flexibilité documentaire, maîtrise du stockage (compression Snappy) et absence de duplication des données.",
                "evidence": [
                    f"Stockage physique le plus faible à 1M : {storage_1m['references'].total_mib:.2f} MiB (508.48 MiB logique BSON)." if "references" in storage_1m else "Compression Snappy efficace.",
                    "Évite la croissance disproportionnée des documents commandes sur les scans analytiques.",
                ],
                "limits": [
                    "Les jointures $lookup restent nettement plus coûteuses que le modèle imbriqué sur les vues détaillées (ex. Q7 à 1M).",
                ],
            },
            {
                "choice": "embedded",
                "title": "Choisir MongoDB Imbriqué",
                "summary": "Optimal lorsque l'application lit principalement des agrégats complets par clé (commande + client + lignes + paiement).",
                "evidence": [
                    "Élimine les $lookup sur Q2 et Q7 : lecture ultra-rapide des historiques et factures complètes.",
                ],
                "limits": [
                    f"Volume logique BSON plus lourd à 1M ({storage_1m['embedded'].logical_mib:.2f} MiB) et anomalie mesurée sur Q4 : {q4_emb.mean_ms:.2f} ms (saturation du cache WiredTiger de 256 MiB)." if (q4_emb and "embedded" in storage_1m and storage_1m["embedded"].logical_mib) else "Duplication des données et sensibilité à la taille du cache.",
                    "Complexifie la mise à jour d'entités partagées (ex. nom client ou prix produit).",
                ],
            },
            {
                "choice": "hybrid",
                "title": "Architecture hybride recommandée",
                "summary": "Conserver MySQL comme source de vérité transactionnelle et répliquer des vues dénormalisées dans MongoDB pour les lectures rapides et catalogues.",
                "evidence": [
                    "Combine la fiabilité ACID/agrégations de MySQL et la faible latence de lecture documentaire de MongoDB Imbriqué (Q2/Q7).",
                    "Permet d'éviter de sacrifier le reporting financier (Q4) à la dénormalisation.",
                ],
                "limits": [
                    "Nécessite un pipeline de synchronisation CDC/ETL et une surveillance d'intégrité continue (telle que l'onglet Validation).",
                ],
            },
        ],
        "caveats": [
            "Les mesures 10k et 100k utilisent 3 warm-ups / 20 répétitions, tandis que 1M utilise 2 warm-ups / 10 répétitions (P95 = P99 = max).",
            "Les buffers sont limités à l'environnement local (InnoDB 128 MiB, WiredTiger 256 MiB, RAM totale 7.88 GiB).",
            "Le volume 5M commandes n'a pas été exécuté localement : aucune extrapolation fictive n'est incluse.",
        ],
    }
