"""Modeles Pydantic v2 pour toutes les reponses REST du backend."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    api_version: str
    protocol_version: str
    data_loaded: bool
    volumes_available: list[int]
    models_available: list[str]
    total_benchmark_executions: int
    total_errors: int


class EnvironmentInfo(BaseModel):
    os: str | None = None
    python_version: str | None = None
    cpu_processor: str | None = None
    cpu_physical_cores: int | None = None
    cpu_logical_cores: int | None = None
    ram_total_gib: float | None = None
    mysql_version: str | None = None
    mysql_buffer_pool_mib: float | None = None
    mongodb_version: str | None = None
    mongodb_cache_mib: float | None = None
    mongodb_replica_set: str | None = None


class HighlightItem(BaseModel):
    query_id: str
    volume_orders: int
    kind: str = Field(description="'winner' ou 'anomaly'")
    model: str
    mean_ms: float
    explanation: str


class OverviewKPIs(BaseModel):
    volumes_tested: int
    models_compared: list[str]
    total_executions: int
    total_errors: int
    equivalence_passed: int
    equivalence_total: int
    validation_all_passed: bool


class OverviewResponse(BaseModel):
    protocol_version: str
    environment: EnvironmentInfo
    kpis: OverviewKPIs
    highlights_1m: list[HighlightItem]
    protocol_notes: list[str]
    storage_caveat: str


class EquivalenceCheck(BaseModel):
    query_id: str
    equal: bool
    reference_model: str
    row_counts: dict[str, int]


class ValidationSummary(BaseModel):
    all_passed: bool
    scope: str
    duration_seconds: float | None = None
    checks: dict[str, bool] = Field(default_factory=dict)
    error_counts: dict[str, int] = Field(default_factory=dict)


class VolumeMetadata(BaseModel):
    volume_orders: int
    run_id: str
    protocol_version: str
    warmups: int
    repetitions: int
    cache_state: str
    index_scenario: str
    total_executions: int
    total_errors: int
    models_available: list[str]
    databases: dict[str, str]
    record_counts: dict[str, dict[str, int]]
    parameters: dict[str, Any]
    equivalence_passed: int
    equivalence_total: int
    equivalence_checks: list[EquivalenceCheck]
    validation: ValidationSummary | None = None
    protocol_notes: list[str] = Field(default_factory=list)


class VolumesResponse(BaseModel):
    protocol_version: str
    count: int
    volumes: list[VolumeMetadata]


class QueryMetric(BaseModel):
    run_id: str
    protocol_version: str
    sgbd: str
    model: str
    volume_orders: int
    cache_state: str
    index_scenario: str
    query_id: str
    query_description: str
    warmups: int
    repetitions_requested: int
    success_count: int
    error_count: int
    mean_ms: float | None = None
    median_ms: float | None = None
    std_dev_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None
    p95_ms: float | None = None
    p99_ms: float | None = None
    row_count: int | None = None
    params_json: dict[str, Any] | None = None
    anomaly_note: str | None = None


class RawQueryExecution(BaseModel):
    run_id: str
    protocol_version: str
    sgbd: str
    model: str
    volume_orders: int
    cache_state: str
    index_scenario: str
    query_id: str
    query_description: str
    repetition: int
    duration_ms: float | None = None
    status: str
    row_count: int | None = None
    error: str | None = None
    params_json: dict[str, Any] | None = None


class BenchmarkResponse(BaseModel):
    protocol_version: str
    filters: dict[str, Any]
    count: int
    protocol_notes: list[str]
    data: list[QueryMetric]
    raw_count: int | None = None
    raw_executions: list[RawQueryExecution] | None = None


class BenchmarkVolumeDetailResponse(BaseModel):
    protocol_version: str
    volume: VolumeMetadata
    count: int
    data: list[QueryMetric]
    raw_count: int | None = None
    raw_executions: list[RawQueryExecution] | None = None


class QueryCatalogItem(BaseModel):
    query_id: str
    description: str
    category: str
    results: list[QueryMetric]


class QueriesCatalogResponse(BaseModel):
    protocol_version: str
    count: int
    data: list[QueryCatalogItem]


class StorageRow(BaseModel):
    protocol_version: str
    sgbd: str
    model: str
    database: str
    engine: str
    volume_orders: int
    object_count: int
    total_records: int
    logical_bytes: int | None = None
    data_bytes: int
    index_bytes: int
    total_bytes: int
    logical_mib: float | None = None
    data_mib: float
    index_mib: float
    total_mib: float
    index_share_percent: float
    bytes_per_order: float
    compression_note: str


class StorageDetailRow(BaseModel):
    protocol_version: str
    sgbd: str
    model: str
    database: str
    object_name: str
    engine: str
    volume_orders: int
    row_count: int
    logical_bytes: int | None = None
    data_bytes: int
    index_bytes: int
    total_bytes: int
    total_mib: float
    compression_note: str


class StorageResponse(BaseModel):
    protocol_version: str
    filters: dict[str, Any]
    count: int
    caveat: str
    data: list[StorageRow]
    details: list[StorageDetailRow] | None = None


class IngestionRow(BaseModel):
    protocol_version: str
    volume_orders: int
    sgbd: str
    model: str
    database: str
    mysql_database: str | None = None
    seed: int | None = None
    batch_size: int | None = None
    stage: str
    duration_seconds: float
    duration_ms: float
    status: str
    rows_processed: int | None = None
    notes: str | None = None
    source_file: str


class IngestionResponse(BaseModel):
    protocol_version: str
    filters: dict[str, Any]
    count: int
    methodology_notes: list[str]
    data: list[IngestionRow]


class ExplainRow(BaseModel):
    protocol_version: str
    sgbd: str
    model: str
    database: str
    volume_orders: int
    query_id: str
    access_types: str | None = None
    indexes_used: str | None = None
    has_full_scan: bool | None = None
    estimated_rows_product: int | None = None
    keys_examined: int | None = None
    docs_or_rows_examined: int | None = None
    actual_exec_time_ms: float | None = None
    actual_rows_returned: int | None = None
    notes: str | None = None
    metric_kind: str


class ExplainResponse(BaseModel):
    protocol_version: str
    filters: dict[str, Any]
    count: int
    notes: list[str]
    data: list[ExplainRow]
    raw_plans: dict[str, Any] | None = None


class ScalingPoint(BaseModel):
    volume_orders: int
    value_ms: float | None = None
    warmups: int
    repetitions: int


class ScalingSeries(BaseModel):
    query_id: str
    query_description: str
    model: str
    metric: str
    points: list[ScalingPoint]
    ratio_100k_vs_10k: float | None = None
    ratio_1M_vs_100k: float | None = None
    ratio_1M_vs_10k: float | None = None


class ScalingResponse(BaseModel):
    protocol_version: str
    metric: str
    filters: dict[str, Any]
    count: int
    protocol_notes: list[str]
    data: list[ScalingSeries]


class ReportListItem(BaseModel):
    slug: str
    title: str
    category: str
    available: bool
    size_bytes: int | None = None


class ReportResponse(BaseModel):
    slug: str
    title: str
    category: str
    content_markdown: str
    size_bytes: int


class ReportsListResponse(BaseModel):
    count: int
    reports: list[ReportListItem]


class HistoricalResponse(BaseModel):
    protocol_version: str = "v1_historical_non_harmonized"
    dataset_type: str
    warning: str
    count: int
    data: list[dict[str, Any]]
