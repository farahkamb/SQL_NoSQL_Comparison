import type { ModelKey } from "@/constants/theme";

// ============================================================
// LIVE STATUS & SCHEMAS
// ============================================================

export interface ModelLiveStatus {
  connected: boolean;
  database: string;
  version?: string | null;
  buffer_pool_mib?: number | null;
  tables?: string[];
  collections?: string[];
  counts: Record<string, number>;
  counts_are_estimated?: boolean;
  error: string | null;
  available_databases?: string[];
}

export interface DatasetInfo {
  key: "10k" | "100k" | "1m";
  label: string;
  volume_orders: number;
  mysql_db: string;
  references_db: string;
  embedded_db: string;
  mysql_available: boolean;
  references_available: boolean;
  embedded_available: boolean;
}

export interface LiveStatusResponse {
  active_dataset: "10k" | "100k" | "1m";
  active_volume_orders: number;
  mysql: ModelLiveStatus;
  mongodb: {
    connected: boolean;
    version: string | null;
    replica_set: string | null;
    is_primary: boolean;
    cache_mib: number | null;
    available_databases: string[];
    error: string | null;
  };
  models: Record<ModelKey, ModelLiveStatus>;
  datasets: DatasetInfo[];
}

export interface SchemaEntity {
  name: string;
  pk: string;
  fields: string[];
  relations: string[];
}

export interface SchemaModelInfo {
  title: string;
  engine: string;
  entity_count: number;
  entities: SchemaEntity[];
}

export type SchemasResponse = Record<ModelKey, SchemaModelInfo>;

// ============================================================
// E-COMMERCE CRUD
// ============================================================

export interface PagedResponse<T> {
  model: ModelKey;
  database: string;
  total: number;
  page: number;
  page_size: number;
  items: T[];
}

export interface CategoryItem {
  id_categorie: number;
  libelle: string;
}

export interface ClientItem {
  id_client: number;
  nom: string;
  email: string;
  ville: string;
  region: string;
  date_inscription: string;
  statut: "ACTIF" | "INACTIF";
}

export interface ClientDetail extends ClientItem {
  order_count: number;
  total_spent: number;
  recent_orders: {
    id_commande: number;
    date_commande: string;
    statut: string;
    montant_total: number;
    ville_livraison: string;
  }[];
}

export interface ProductItem {
  id_produit: number;
  id_categorie: number;
  categorie: string;
  nom: string;
  prix: number;
  actif: boolean;
  quantite: number;
  seuil_alerte: number;
}

export interface OrderSummary {
  id_commande: number;
  id_client: number;
  nom_client: string;
  date_commande: string;
  statut: string;
  montant_total: number;
  ville_livraison: string;
  statut_paiement: string | null;
  mode_paiement: string | null;
}

export interface OrderDetail {
  model: ModelKey;
  database: string;
  id_commande: number;
  date_commande: string;
  statut: string;
  montant_total: number;
  ville_livraison: string;
  client: {
    id_client: number;
    nom: string;
    email: string;
    ville: string;
  };
  lignes_commande: {
    id_ligne: number;
    id_produit: number;
    nom_produit: string;
    quantite: number;
    prix_unitaire: number;
    sous_total: number;
  }[];
  paiement: {
    id_paiement?: number;
    date_paiement: string;
    mode_paiement: string;
    montant: number;
    statut: string;
  } | null;
}

// ============================================================
// MIGRATION & VALIDATION
// ============================================================

export interface TargetPreview {
  database: string;
  exists: boolean;
  non_empty: boolean;
  total_documents: number;
  counts: Record<string, number>;
  is_protected_reference: boolean;
}

export interface MigrationPreviewResponse {
  source_mysql_db: string;
  source_counts: Record<string, number>;
  source_total_rows: number;
  target_references: TargetPreview;
  target_embedded: TargetPreview;
  warning: string;
}

export interface MigrationLog {
  ts: string;
  level: "info" | "warn" | "error";
  message: string;
}

export interface MigrationStatusResponse {
  status: "idle" | "running" | "completed" | "failed";
  source_mysql_db: string | null;
  target_ref_db: string | null;
  target_emb_db: string | null;
  targets: string[];
  current_phase: string | null;
  current_entity: string | null;
  processed_units: number;
  total_units: number;
  progress_percent: number;
  started_at: string | null;
  finished_at: string | null;
  elapsed_seconds: number;
  logs: MigrationLog[];
  errors: string[];
  summary: {
    source_mysql_db: string;
    targets: Record<string, { database: string; duration_seconds: number; total_documents: number; counts: Record<string, number> }>;
  } | null;
}

export interface ValidationResponse {
  source_mysql_db: string;
  target_ref_db: string;
  target_emb_db: string;
  ref_exists: boolean;
  emb_exists: boolean;
  duration_seconds: number;
  validation_scope: string;
  count_checks: {
    entity: string;
    mysql: number;
    references: number | null;
    embedded: number | null;
    references_match: boolean | null;
    embedded_match: boolean | null;
  }[];
  financial_checks: {
    metric: string;
    mysql: number;
    references: number | null;
    embedded: number | null;
    references_match: boolean | null;
    embedded_match: boolean | null;
  }[];
  duplicates: Record<string, number | null>;
  relations: Record<string, number | string | null>;
  summary: {
    conforming: number;
    missing: number;
    different: number;
    errors_detected: number;
    sample_checked: number;
    conformity_rate_pct: number;
    all_passed: boolean;
  };
  errors: { scope: string; model: string; entity: string; detail: string }[];
}

// ============================================================
// QUERIES LAB (Q1-Q10) & INDEXES
// ============================================================

export interface QueryCatalogEntry {
  id: string;
  name: string;
  type: "lecture" | "jointure" | "agregation" | "mise_a_jour";
  mutates_data: boolean;
  description: string;
  business_goal: string;
  params: string[];
  sql_code: string;
  mongo_ref_code: string;
  mongo_emb_code: string;
}

export interface QueryDefaults {
  dataset: string;
  id_client: number;
  id_commande: number;
  id_produit: number;
  date_debut: string;
  date_fin: string;
  nouveau_statut: string;
  nouveau_prix: number;
  utilisateur: string;
}

export interface QueryExecResult {
  query_id: string;
  model: ModelKey;
  database: string;
  duration_ms: number | null;
  row_count: number;
  truncated: boolean;
  rows: Record<string, unknown>[];
  rolled_back: boolean;
  error: string | null;
}

export interface CompareQueryResponse {
  query_id: string;
  dataset: string;
  params_used: Record<string, unknown>;
  dry_run_rollback: boolean;
  fastest_model: ModelKey | null;
  speedups_vs_fastest: Partial<Record<ModelKey, number | null>>;
  equivalence: {
    row_counts: Record<string, number>;
    counts_equal: boolean;
    values_equal: boolean | null;
    equivalent: boolean;
  } | null;
  results: Partial<Record<ModelKey, QueryExecResult>>;
}

export interface IndexEntry {
  entity: string;
  name: string;
  fields: string[];
  unique: boolean;
  type: string;
  is_essential: boolean;
  partial?: boolean;
}

export interface IndexesResponse {
  model: ModelKey;
  database: string;
  count: number;
  indexes: IndexEntry[];
}

export interface ExplainResult {
  model: ModelKey;
  database: string;
  query_id: string;
  explain_type: string;
  collection?: string;
  access_types: string[];
  indexes_used: string[];
  has_full_scan: boolean;
  estimated_rows_product: number | null;
  keys_examined: number | null;
  docs_or_rows_examined: number | null;
  actual_rows_returned?: number | null;
  actual_exec_time_ms: number | null;
  raw_plan: Record<string, unknown>;
}

export interface CompareIndexResponse {
  model: ModelKey;
  query_id: string;
  dataset: string;
  kept: boolean;
  before: { duration_ms: number | null; indexes_used: string[]; has_full_scan: boolean; docs_or_rows_examined: number | null };
  after: { duration_ms: number | null; indexes_used: string[]; has_full_scan: boolean; docs_or_rows_examined: number | null };
  gain_percent: number | null;
}

// ============================================================
// BENCHMARKS V2.0, STORAGE, SCALING & RECOMMENDATIONS
// ============================================================

export interface QueryMetricRow {
  model: ModelKey;
  volume_orders: number;
  query_id: string;
  query_description: string;
  warmups: number;
  repetitions_requested: number;
  success_count: number;
  error_count: number;
  mean_ms: number | null;
  median_ms: number | null;
  std_dev_ms: number | null;
  min_ms: number | null;
  max_ms: number | null;
  p95_ms: number | null;
  p99_ms: number | null;
  row_count: number | null;
  anomaly_note: string | null;
}

export interface BenchmarkResponse {
  protocol_version: string;
  count: number;
  protocol_notes: string[];
  data: QueryMetricRow[];
}

export interface StorageDetail {
  name: string;
  data_mib: number;
  index_mib: number;
  total_disk_mib: number;
  logical_size_mib: number | null;
}

export interface LiveStorageModel {
  database: string;
  engine?: string;
  data_mib?: number;
  index_mib?: number;
  total_disk_mib?: number;
  logical_size_mib?: number | null;
  details?: StorageDetail[];
  error: string | null;
}

export interface LiveStorageResponse {
  dataset: string;
  volume_orders: number;
  storage_caveat: string;
  models: Record<ModelKey, LiveStorageModel>;
}

export interface LoadTestStatusResponse {
  status: "idle" | "running" | "completed" | "failed";
  dataset: string | null;
  volume_orders: number | null;
  models: string[];
  queries: string[];
  warmups: number;
  repetitions: number;
  current_model: string | null;
  current_query: string | null;
  completed_executions: number;
  total_executions: number;
  error_count: number;
  progress_percent: number;
  elapsed_seconds: number;
  host_ram_used_pct: number | null;
  host_cpu_pct: number | null;
  started_at: string | null;
  finished_at: string | null;
  results: {
    query_id: string;
    model: ModelKey;
    volume_orders: number;
    executions: number;
    success_count: number;
    error_count: number;
    row_count: number;
    mean_ms: number | null;
    median_ms: number | null;
    std_dev_ms: number | null;
    min_ms: number | null;
    max_ms: number | null;
    p95_ms: number | null;
    p99_ms: number | null;
  }[];
  errors: string[];
}

export interface ScalingSeries {
  model: ModelKey;
  query_id: string;
  query_description?: string;
  metric: string;
  points: { volume_orders: number; value_ms: number | null; warmups?: number; repetitions?: number }[];
  ratio_100k_vs_10k: number | null;
  ratio_1M_vs_100k: number | null;
  ratio_1M_vs_10k: number | null;
}

export interface ScalingResponse {
  protocol_version?: string;
  metric: string;
  count: number;
  protocol_notes?: string[];
  data: ScalingSeries[];
}

export interface RecommendationCategory {
  label: string;
  winner: ModelKey | null;
  avg_mean_ms?: Partial<Record<ModelKey, number>>;
  per_query?: { query_id: string; winner: ModelKey; timings_ms: Partial<Record<ModelKey, number>> }[];
  ranking?: { model: ModelKey; total_disk_mib: number; logical_size_mib: number | null }[];
  avg_ratio?: Partial<Record<ModelKey, number>>;
}

export interface RecommendationsResponse {
  source: string;
  categories: {
    simple_reads: RecommendationCategory;
    joins: RecommendationCategory;
    aggregations: RecommendationCategory;
    writes: RecommendationCategory;
    disk_usage: RecommendationCategory;
    scaling: RecommendationCategory;
  };
  decision_matrix: {
    choice: ModelKey | "hybrid";
    title: string;
    summary: string;
    evidence: string[];
    limits: string[];
  }[];
  caveats: string[];
}

export interface OverviewResponse {
  kpis: {
    volumes_tested: number;
    models_compared: string[];
    total_executions: number;
    total_errors: number;
    equivalence_passed: number;
    equivalence_total: number;
    validation_all_passed: boolean;
  };
  protocol_notes: string[];
  storage_caveat: string;
}
