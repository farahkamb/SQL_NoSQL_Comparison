"""Depot centralise en memoire (charge une seule fois au demarrage FastAPI)."""

from __future__ import annotations

import json
from typing import Any

from app.config import (
    ALLOWED_REPORTS,
    QUERY_CATEGORIES,
    QUERY_LABELS,
    SUPPORTED_METRICS,
    SUPPORTED_MODELS,
    SUPPORTED_QUERIES,
    SUPPORTED_VOLUMES,
    Settings,
)
from app.schemas import (
    EnvironmentInfo,
    EquivalenceCheck,
    ExplainRow,
    HighlightItem,
    IngestionRow,
    OverviewKPIs,
    OverviewResponse,
    QueryCatalogItem,
    QueryMetric,
    RawQueryExecution,
    ReportListItem,
    ReportResponse,
    ScalingPoint,
    ScalingSeries,
    StorageDetailRow,
    StorageRow,
    ValidationSummary,
    VolumeMetadata,
)
from app.services.data_loader import (
    DataLoadError,
    parse_optional_json,
    read_csv_rows,
    read_json_file,
    read_markdown_safe,
    to_optional_bool,
    to_optional_float,
    to_optional_int,
    to_optional_str,
)


ANOMALY_NOTES: dict[tuple[int, str, str], str] = {
    (1000000, "embedded", "Q4"): (
        "Index non couvrant idx_emb_paiement_statut_date retournant 849 426 cles (~85 %) "
        "et declenchant autant de FETCH sur 793.7 MiB BSON pour un cache WiredTiger de 256 MiB "
        "(cache thrashing). Mesure reelle conservee sans modification."
    ),
    (1000000, "embedded", "Q3"): (
        "4 796 lectures aleatoires FETCH de documents complets imbriques depassant plus vite "
        "le cache WiredTiger de 256 MiB que references ou InnoDB."
    ),
}

STORAGE_CAVEAT = (
    "MySQL InnoDB rapporte l'espace alloue non compresse (pages 16 KiB) et ne fournit pas "
    "de taille logique equivalente. MongoDB WiredTiger rapporte l'espace compresse sur disque "
    "(storageSize, compression Snappy par defaut) et la taille logique BSON non compressee (size)."
)

INGESTION_METHODOLOGY_NOTES = [
    "Ne pas comparer directement 'data_generation_and_load' (MySQL : generation Python + INSERT) "
    "avec 'migration_from_mysql' (MongoDB : extraction MySQL + transformation BSON + insert_many).",
    "A 1 000 000 commandes, la base MySQL 'ecommerce' existait deja : aucune ligne d'ingestion "
    "MySQL n'est presentee afin d'eviter toute valeur inventee.",
    "A 1 000 000 commandes, la duree de validation MongoDB provient de "
    "mongodb_validation_report.json (comptages + relations + sommes exactes + echantillon "
    "stratifie de 1 000 commandes) et est explicitement marquee via 'source_file'.",
    "A 10 000 commandes, 'analyze_tables' a ete execute apres la premiere passe d'ingestion "
    "MySQL et n'apparait donc que dans ingestion_mysql.csv de 100 000 commandes.",
]


class DataRepository:
    """Charge et indexe en lecture seule l'ensemble des resultats v2.0 et v1 historiques."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.volumes: dict[int, VolumeMetadata] = {}
        self.query_metrics: list[QueryMetric] = []
        self.raw_executions: list[RawQueryExecution] = []
        self.storage_summary: list[StorageRow] = []
        self.storage_details: list[StorageDetailRow] = []
        self.storage_caveat: str = STORAGE_CAVEAT
        self.ingestion_rows: list[IngestionRow] = []
        self.explain_rows: list[ExplainRow] = []
        self.explain_raw_plans: dict[int, dict[str, Any]] = {}
        self.environment = EnvironmentInfo()
        self.historical_datasets: dict[str, list[dict[str, Any]]] = {}
        self.loaded: bool = False

    def load(self) -> None:
        """Charge integralement les fichiers CSV/JSON depuis le depot."""
        for vol in SUPPORTED_VOLUMES:
            self._load_volume(vol)
        self._load_historical()
        self.loaded = True

    def _load_volume(self, volume: int) -> None:
        base = self.settings.results_dir / f"{volume}_orders" / "v2_harmonized"
        three = base / "three_models"

        # 1. Metadonnees de run
        run_meta = read_json_file(three / "run_metadata.json")
        env = run_meta.get("environment", {})
        server_info = run_meta.get("server_info", {})
        mysql_info = server_info.get("mysql", {})
        mongo_info = server_info.get("mongodb", {})
        if not self.environment.os:
            bp_bytes = mysql_info.get("innodb_buffer_pool_size_bytes")
            self.environment = EnvironmentInfo(
                os=env.get("os"),
                python_version=env.get("python_version"),
                cpu_processor=env.get("cpu_processor"),
                cpu_physical_cores=env.get("cpu_physical_cores"),
                cpu_logical_cores=env.get("cpu_logical_cores"),
                ram_total_gib=env.get("ram_total_gib"),
                mysql_version=mysql_info.get("version"),
                mysql_buffer_pool_mib=round(bp_bytes / (1024 ** 2), 2) if bp_bytes else None,
                mongodb_version=mongo_info.get("version"),
                mongodb_cache_mib=256.0,
                mongodb_replica_set=mongo_info.get("replica_set_name"),
            )

        # 2. Validation d'integrite MongoDB / MySQL
        val_json = read_json_file(three / "mongodb_validation_report.json")
        val_scope = val_json.get("validation_scope") or "full_doc_by_doc"
        validation = ValidationSummary(
            all_passed=bool(val_json.get("all_passed", False)),
            scope=val_scope,
            duration_seconds=to_optional_float(val_json.get("duration_seconds")),
            checks={k: bool(v) for k, v in val_json.get("checks", {}).items()},
            error_counts={k: int(v) for k, v in val_json.get("error_counts", {}).items()},
        )

        # 3. Equivalence Q1-Q8
        eq_checks: list[EquivalenceCheck] = []
        for qid, payload in sorted(run_meta.get("equivalence_checks", {}).items()):
            eq_checks.append(
                EquivalenceCheck(
                    query_id=qid,
                    equal=bool(payload.get("equal", False)),
                    reference_model=str(payload.get("reference_model", "mysql")),
                    row_counts={k: int(v) for k, v in payload.get("row_counts", {}).items()},
                )
            )

        warmups = int(run_meta.get("warmups", 0))
        reps = int(run_meta.get("repetitions", 0))
        notes: list[str] = []
        if volume == 1000000:
            notes.append(
                "Volume 1M execute avec 2 warm-ups et 10 repetitions "
                "(P95 et P99 coincident avec max_ms selon la methode nearest-rank)."
            )
            notes.append(
                "Validation 1M realisee sur tous les comptages, relations, sommes financieres "
                "et un echantillon stratifie de 1 000 commandes (contre doc-par-doc a 10k/100k)."
            )
        else:
            notes.append(
                f"Volume {volume:,} execute avec {warmups} warm-ups et {reps} repetitions."
            )

        # 4. Resume des requetes
        raw_params = run_meta.get("parameters")
        parsed_params = json.loads(raw_params) if isinstance(raw_params, str) else (raw_params or {})

        summary_rows = read_csv_rows(three / "queries_summary.csv")
        vol_errors = 0
        for row in summary_rows:
            model = str(row["model"])
            qid = str(row["query_id"])
            err_cnt = to_optional_int(row.get("error_count")) or 0
            vol_errors += err_cnt
            self.query_metrics.append(
                QueryMetric(
                    run_id=str(row["run_id"]),
                    protocol_version=str(row["protocol_version"]),
                    sgbd=str(row["sgbd"]),
                    model=model,
                    volume_orders=int(row["volume_orders"]),
                    cache_state=str(row["cache_state"]),
                    index_scenario=str(row["index_scenario"]),
                    query_id=qid,
                    query_description=str(row["query_description"]),
                    warmups=int(row["warmups"]),
                    repetitions_requested=int(row["repetitions_requested"]),
                    success_count=int(row["success_count"]),
                    error_count=err_cnt,
                    mean_ms=to_optional_float(row.get("mean_ms")),
                    median_ms=to_optional_float(row.get("median_ms")),
                    std_dev_ms=to_optional_float(row.get("std_dev_ms")),
                    min_ms=to_optional_float(row.get("min_ms")),
                    max_ms=to_optional_float(row.get("max_ms")),
                    p95_ms=to_optional_float(row.get("p95_ms")),
                    p99_ms=to_optional_float(row.get("p99_ms")),
                    row_count=to_optional_int(row.get("row_count")),
                    params_json=parse_optional_json(row.get("params_json")),
                    anomaly_note=ANOMALY_NOTES.get((volume, model, qid)),
                )
            )

        # 5. Executions brutes
        raw_rows = read_csv_rows(three / "queries_raw.csv")
        for row in raw_rows:
            self.raw_executions.append(
                RawQueryExecution(
                    run_id=str(row["run_id"]),
                    protocol_version=str(row["protocol_version"]),
                    sgbd=str(row["sgbd"]),
                    model=str(row["model"]),
                    volume_orders=int(row["volume_orders"]),
                    cache_state=str(row["cache_state"]),
                    index_scenario=str(row["index_scenario"]),
                    query_id=str(row["query_id"]),
                    query_description=str(row["query_description"]),
                    repetition=int(row["repetition"]),
                    duration_ms=to_optional_float(row.get("duration_ms")),
                    status=str(row["status"]),
                    row_count=to_optional_int(row.get("row_count")),
                    error=to_optional_str(row.get("error")),
                    params_json=parse_optional_json(row.get("params_json")),
                )
            )

        # 6. Stockage
        sto_meta = read_json_file(three / "storage_metadata.json", required=False)
        if sto_meta.get("caveat"):
            self.storage_caveat = str(sto_meta["caveat"])

        for row in read_csv_rows(three / "storage_summary.csv"):
            self.storage_summary.append(
                StorageRow(
                    protocol_version=str(row["protocol_version"]),
                    sgbd=str(row["sgbd"]),
                    model=str(row["model"]),
                    database=str(row["database"]),
                    engine=str(row["engine"]),
                    volume_orders=int(row["volume_orders"]),
                    object_count=int(row["object_count"]),
                    total_records=int(row["total_records"]),
                    logical_bytes=to_optional_int(row.get("logical_bytes")),
                    data_bytes=int(row["data_bytes"]),
                    index_bytes=int(row["index_bytes"]),
                    total_bytes=int(row["total_bytes"]),
                    logical_mib=to_optional_float(row.get("logical_mib")),
                    data_mib=float(row["data_mib"]),
                    index_mib=float(row["index_mib"]),
                    total_mib=float(row["total_mib"]),
                    index_share_percent=float(row["index_share_percent"]),
                    bytes_per_order=float(row["bytes_per_order"]),
                    compression_note=str(row["compression_note"]),
                )
            )

        for row in read_csv_rows(three / "storage_details.csv"):
            self.storage_details.append(
                StorageDetailRow(
                    protocol_version=str(row["protocol_version"]),
                    sgbd=str(row["sgbd"]),
                    model=str(row["model"]),
                    database=str(row["database"]),
                    object_name=str(row["object_name"]),
                    engine=str(row["engine"]),
                    volume_orders=volume,
                    row_count=int(row["row_count"]),
                    logical_bytes=to_optional_int(row.get("logical_bytes")),
                    data_bytes=int(row["data_bytes"]),
                    index_bytes=int(row["index_bytes"]),
                    total_bytes=int(row["total_bytes"]),
                    total_mib=float(row["total_mib"]),
                    compression_note=str(row["compression_note"]),
                )
            )

        # 7. Ingestion MySQL (optionnelle pour 1M) & MongoDB
        mysql_ing_path = base / "ingestion_mysql.csv"
        if mysql_ing_path.is_file():
            for row in read_csv_rows(mysql_ing_path):
                self.ingestion_rows.append(
                    IngestionRow(
                        protocol_version=str(row["protocol_version"]),
                        volume_orders=int(row["volume_orders"]),
                        sgbd=str(row["sgbd"]),
                        model=str(row["model"]),
                        database=str(row["database"]),
                        mysql_database=str(row["database"]),
                        seed=to_optional_int(row.get("seed")),
                        batch_size=to_optional_int(row.get("batch_size")),
                        stage=str(row["stage"]),
                        duration_seconds=float(row["duration_seconds"]),
                        duration_ms=float(row["duration_ms"]),
                        status=str(row["status"]),
                        rows_processed=to_optional_int(row.get("rows_processed")),
                        notes=to_optional_str(row.get("notes")),
                        source_file=f"benchmark/results/{volume}_orders/v2_harmonized/ingestion_mysql.csv",
                    )
                )

        has_mongo_validation_stage = False
        for row in read_csv_rows(three / "ingestion_mongodb.csv"):
            if row["stage"] == "validation_integrity":
                has_mongo_validation_stage = True
            self.ingestion_rows.append(
                IngestionRow(
                    protocol_version=str(row["protocol_version"]),
                    volume_orders=int(row["volume_orders"]),
                    sgbd=str(row["sgbd"]),
                    model=str(row["model"]),
                    database=str(row["database"]),
                    mysql_database=to_optional_str(row.get("mysql_database")),
                    seed=None,
                    batch_size=None,
                    stage=str(row["stage"]),
                    duration_seconds=float(row["duration_seconds"]),
                    duration_ms=float(row["duration_ms"]),
                    status=str(row["status"]),
                    rows_processed=to_optional_int(row.get("rows_processed")),
                    notes=to_optional_str(row.get("notes")),
                    source_file=(
                        f"benchmark/results/{volume}_orders/v2_harmonized/three_models/ingestion_mongodb.csv"
                    ),
                )
            )

        # Fusion transparente de la validation 1M depuis mongodb_validation_report.json
        if not has_mongo_validation_stage and validation.duration_seconds is not None:
            self.ingestion_rows.append(
                IngestionRow(
                    protocol_version=self.settings.protocol_version,
                    volume_orders=volume,
                    sgbd="MongoDB",
                    model="both",
                    database=(
                        f"{val_json.get('db_references', '')}+{val_json.get('db_embedded', '')}"
                    ),
                    mysql_database=to_optional_str(val_json.get("mysql_database")),
                    seed=None,
                    batch_size=None,
                    stage="validation_integrity",
                    duration_seconds=round(validation.duration_seconds, 6),
                    duration_ms=round(validation.duration_seconds * 1000, 3),
                    status="SUCCESS" if validation.all_passed else "ERROR",
                    rows_processed=sum(val_json.get("source_counts", {}).values()) or None,
                    notes=(
                        f"scope={validation.scope}; "
                        f"errors={json.dumps(validation.error_counts, ensure_ascii=False)}"
                    ),
                    source_file=(
                        f"benchmark/results/{volume}_orders/v2_harmonized/three_models/"
                        "mongodb_validation_report.json"
                    ),
                )
            )

        # 8. Plans d'execution
        for row in read_csv_rows(three / "explain_summary.csv"):
            qid = str(row["query_id"])
            model = str(row["model"])
            metric_kind = (
                "explain_json_only"
                if (model == "mysql" and qid in {"Q9", "Q10"})
                else ("explain_analyze" if model == "mysql" else "execution_stats")
            )
            self.explain_rows.append(
                ExplainRow(
                    protocol_version=str(row["protocol_version"]),
                    sgbd=str(row["sgbd"]),
                    model=model,
                    database=str(row["database"]),
                    volume_orders=int(row["volume_orders"]),
                    query_id=qid,
                    access_types=to_optional_str(row.get("access_types")),
                    indexes_used=to_optional_str(row.get("indexes_used")),
                    has_full_scan=to_optional_bool(row.get("has_full_scan")),
                    estimated_rows_product=to_optional_int(row.get("estimated_rows_product")),
                    keys_examined=to_optional_int(row.get("keys_examined")),
                    docs_or_rows_examined=to_optional_int(row.get("docs_or_rows_examined")),
                    actual_exec_time_ms=to_optional_float(row.get("actual_exec_time_ms")),
                    actual_rows_returned=to_optional_int(row.get("actual_rows_returned")),
                    notes=to_optional_str(row.get("notes")),
                    metric_kind=metric_kind,
                )
            )
        self.explain_raw_plans[volume] = read_json_file(three / "explain_plans.json")

        # 9. Metadonnees globales du volume
        dbs = {
            "mysql": str(mysql_info.get("database", "")),
            "references": str(run_meta.get("models_status", {}).get("references", {}).get("database", "")),
            "embedded": str(run_meta.get("models_status", {}).get("embedded", {}).get("database", "")),
        }
        self.volumes[volume] = VolumeMetadata(
            volume_orders=volume,
            run_id=str(run_meta.get("run_id", "")),
            protocol_version=self.settings.protocol_version,
            warmups=warmups,
            repetitions=reps,
            cache_state=str(run_meta.get("cache_state", "warm")),
            index_scenario=str(run_meta.get("index_scenario", "with_indexes")),
            total_executions=len(raw_rows),
            total_errors=vol_errors,
            models_available=list(run_meta.get("requested_models", SUPPORTED_MODELS)),
            databases=dbs,
            record_counts=run_meta.get("record_counts", {}),
            parameters=parsed_params,
            equivalence_passed=sum(1 for e in eq_checks if e.equal),
            equivalence_total=len(eq_checks),
            equivalence_checks=eq_checks,
            validation=validation,
            protocol_notes=notes,
        )

    def _load_historical(self) -> None:
        """Charge les resultats historiques v1 dans un espace strictement isole."""
        v1_10k = self.settings.reports_dir / "tables" / "historical_v1_10k_three_models.csv"
        if v1_10k.is_file():
            self.historical_datasets["10k_v1"] = [
                {
                    "protocol": row["protocol"],
                    "volume_orders": int(row["volume_orders"]),
                    "query_id": row["query_id"],
                    "mysql_mean_ms": to_optional_float(row.get("mysql_mean_ms")),
                    "mongo_ref_with_idx_mean_ms": to_optional_float(row.get("mongo_ref_with_idx_mean_ms")),
                    "mongo_emb_with_idx_mean_ms": to_optional_float(row.get("mongo_emb_with_idx_mean_ms")),
                }
                for row in read_csv_rows(v1_10k)
            ]

        v1_load = self.settings.results_dir / "1000000_orders" / "benchmark_load_summary.csv"
        if v1_load.is_file():
            self.historical_datasets["1m_load_v1"] = [
                {
                    "concurrency": int(row["concurrency"]),
                    "query": row["query"],
                    "successful_requests": int(row["successful_requests"]),
                    "failed_requests": int(row["failed_requests"]),
                    "mean_seconds": to_optional_float(row.get("mean_seconds")),
                    "median_seconds": to_optional_float(row.get("median_seconds")),
                    "p95_seconds": to_optional_float(row.get("p95_seconds")),
                    "min_seconds": to_optional_float(row.get("min_seconds")),
                    "max_seconds": to_optional_float(row.get("max_seconds")),
                    "throughput_requests_per_second": to_optional_float(
                        row.get("throughput_requests_per_second")
                    ),
                    "total_wall_time_seconds": to_optional_float(row.get("total_wall_time_seconds")),
                }
                for row in read_csv_rows(v1_load)
            ]

    # ------------------------------------------------------------------
    # Methodes de lecture / filtrage
    # ------------------------------------------------------------------

    def get_overview(self) -> OverviewResponse:
        total_exec = sum(v.total_executions for v in self.volumes.values())
        total_err = sum(v.total_errors for v in self.volumes.values())
        eq_pass = sum(v.equivalence_passed for v in self.volumes.values())
        eq_total = sum(v.equivalence_total for v in self.volumes.values())
        val_ok = all(
            (v.validation.all_passed if v.validation else False)
            for v in self.volumes.values()
        )

        # Highlights 1M calcules sur les vraies donnees
        highlights: list[HighlightItem] = []
        m1 = [r for r in self.query_metrics if r.volume_orders == 1000000 and r.mean_ms is not None]
        by_q: dict[str, list[QueryMetric]] = {}
        for r in m1:
            by_q.setdefault(r.query_id, []).append(r)
        for qid in SUPPORTED_QUERIES:
            rows = by_q.get(qid, [])
            if not rows:
                continue
            winner = min(rows, key=lambda x: x.mean_ms or float("inf"))
            highlights.append(
                HighlightItem(
                    query_id=qid,
                    volume_orders=1000000,
                    kind="winner",
                    model=winner.model,
                    mean_ms=round(float(winner.mean_ms), 3),
                    explanation=f"Modele le plus rapide sur {qid} a 1M commandes.",
                )
            )
            for row in rows:
                if row.anomaly_note:
                    highlights.append(
                        HighlightItem(
                            query_id=qid,
                            volume_orders=1000000,
                            kind="anomaly",
                            model=row.model,
                            mean_ms=round(float(row.mean_ms), 3),
                            explanation=row.anomaly_note,
                        )
                    )

        return OverviewResponse(
            protocol_version=self.settings.protocol_version,
            environment=self.environment,
            kpis=OverviewKPIs(
                volumes_tested=len(self.volumes),
                models_compared=list(SUPPORTED_MODELS),
                total_executions=total_exec,
                total_errors=total_err,
                equivalence_passed=eq_pass,
                equivalence_total=eq_total,
                validation_all_passed=val_ok,
            ),
            highlights_1m=highlights,
            protocol_notes=[
                "10k et 100k : 3 warm-ups et 20 repetitions (600 executions chacun).",
                "1M : 2 warm-ups et 10 repetitions (300 executions, P95 = P99 = max en nearest-rank).",
                "Resultats historiques v1 strictement isoles sur GET /api/historical.",
            ],
            storage_caveat=self.storage_caveat,
        )

    def get_benchmarks(
        self,
        volume: int | None = None,
        model: str | None = None,
        query_id: str | None = None,
        include_raw: bool = False,
    ) -> tuple[list[QueryMetric], list[RawQueryExecution] | None, list[str]]:
        metrics = [
            r
            for r in self.query_metrics
            if (volume is None or r.volume_orders == volume)
            and (model is None or r.model == model)
            and (query_id is None or r.query_id == query_id)
        ]
        raw: list[RawQueryExecution] | None = None
        if include_raw:
            raw = [
                r
                for r in self.raw_executions
                if (volume is None or r.volume_orders == volume)
                and (model is None or r.model == model)
                and (query_id is None or r.query_id == query_id)
            ]
        notes: list[str] = []
        target_vols = [volume] if volume is not None else sorted(self.volumes.keys())
        for v in target_vols:
            if v in self.volumes:
                notes.extend(self.volumes[v].protocol_notes)
        return metrics, raw, notes

    def get_queries_catalog(self, category: str | None = None) -> list[QueryCatalogItem]:
        items: list[QueryCatalogItem] = []
        for qid in SUPPORTED_QUERIES:
            cat = QUERY_CATEGORIES[qid]
            if category is not None and cat != category:
                continue
            rows = [r for r in self.query_metrics if r.query_id == qid]
            items.append(
                QueryCatalogItem(
                    query_id=qid,
                    description=QUERY_LABELS[qid],
                    category=cat,
                    results=rows,
                )
            )
        return items

    def get_storage(
        self,
        volume: int | None = None,
        model: str | None = None,
        include_details: bool = False,
    ) -> tuple[list[StorageRow], list[StorageDetailRow] | None]:
        rows = [
            r
            for r in self.storage_summary
            if (volume is None or r.volume_orders == volume)
            and (model is None or r.model == model)
        ]
        details: list[StorageDetailRow] | None = None
        if include_details:
            details = [
                d
                for d in self.storage_details
                if (volume is None or d.volume_orders == volume)
                and (model is None or d.model == model)
            ]
        return rows, details

    def get_ingestion(
        self,
        volume: int | None = None,
        model: str | None = None,
        stage: str | None = None,
    ) -> list[IngestionRow]:
        return [
            r
            for r in self.ingestion_rows
            if (volume is None or r.volume_orders == volume)
            and (model is None or r.model == model)
            and (stage is None or r.stage == stage)
        ]

    def get_explain(
        self,
        volume: int | None = None,
        model: str | None = None,
        query_id: str | None = None,
        include_raw_plan: bool = False,
    ) -> tuple[list[ExplainRow], dict[str, Any] | None]:
        rows = [
            r
            for r in self.explain_rows
            if (volume is None or r.volume_orders == volume)
            and (model is None or r.model == model)
            and (query_id is None or r.query_id == query_id)
        ]
        raw_out: dict[str, Any] | None = None
        if include_raw_plan:
            raw_out = {}
            target_vols = [volume] if volume is not None else sorted(self.explain_raw_plans.keys())
            for v in target_vols:
                plan_doc = self.explain_raw_plans.get(v, {})
                filtered_vol: dict[str, Any] = {}
                target_models = [model] if model is not None else list(SUPPORTED_MODELS)
                for m in target_models:
                    if m == "mysql":
                        src = plan_doc.get("mysql", {})
                    else:
                        src = plan_doc.get("mongodb", {}).get(m, {})
                    if not src:
                        continue
                    if query_id is not None:
                        if query_id in src:
                            filtered_vol[m] = {query_id: src[query_id]}
                    else:
                        filtered_vol[m] = src
                raw_out[str(v)] = filtered_vol
        return rows, raw_out

    def get_scaling(
        self,
        model: str | None = None,
        query_id: str | None = None,
        metric: str = "mean_ms",
    ) -> list[ScalingSeries]:
        if metric not in SUPPORTED_METRICS:
            raise ValueError(f"Metrique invalide : {metric}")
        target_queries = [query_id] if query_id is not None else list(SUPPORTED_QUERIES)
        target_models = [model] if model is not None else list(SUPPORTED_MODELS)
        vols = sorted(self.volumes.keys())

        series: list[ScalingSeries] = []
        for qid in target_queries:
            for m in target_models:
                points: list[ScalingPoint] = []
                vals: dict[int, float | None] = {}
                for v in vols:
                    match = next(
                        (
                            r
                            for r in self.query_metrics
                            if r.volume_orders == v and r.model == m and r.query_id == qid
                        ),
                        None,
                    )
                    val = getattr(match, metric) if match is not None else None
                    vals[v] = val
                    points.append(
                        ScalingPoint(
                            volume_orders=v,
                            value_ms=round(float(val), 6) if val is not None else None,
                            warmups=self.volumes[v].warmups,
                            repetitions=self.volumes[v].repetitions,
                        )
                    )

                def _ratio(num: int, den: int) -> float | None:
                    a, b = vals.get(num), vals.get(den)
                    if a is None or b is None or b == 0:
                        return None
                    return round(a / b, 2)

                series.append(
                    ScalingSeries(
                        query_id=qid,
                        query_description=QUERY_LABELS[qid],
                        model=m,
                        metric=metric,
                        points=points,
                        ratio_100k_vs_10k=_ratio(100000, 10000),
                        ratio_1M_vs_100k=_ratio(1000000, 100000),
                        ratio_1M_vs_10k=_ratio(1000000, 10000),
                    )
                )
        return series

    def list_reports(self) -> list[ReportListItem]:
        items: list[ReportListItem] = []
        for slug, info in ALLOWED_REPORTS.items():
            path = self.settings.repo_root / info["relative_path"]
            available = path.is_file()
            items.append(
                ReportListItem(
                    slug=slug,
                    title=info["title"],
                    category=info["category"],
                    available=available,
                    size_bytes=path.stat().st_size if available else None,
                )
            )
        return items

    def get_report(self, slug: str) -> ReportResponse:
        info = ALLOWED_REPORTS.get(slug)
        if info is None:
            raise KeyError(slug)
        content, size = read_markdown_safe(self.settings.repo_root, info["relative_path"])
        return ReportResponse(
            slug=slug,
            title=info["title"],
            category=info["category"],
            content_markdown=content,
            size_bytes=size,
        )

    def get_historical(self, dataset_type: str) -> list[dict[str, Any]]:
        if dataset_type not in self.historical_datasets:
            raise KeyError(dataset_type)
        return self.historical_datasets[dataset_type]
