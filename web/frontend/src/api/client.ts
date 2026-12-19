import type {
  BenchmarkResponse,
  CategoryItem,
  ClientDetail,
  ClientItem,
  CompareIndexResponse,
  CompareQueryResponse,
  ExplainResult,
  IndexesResponse,
  LiveStatusResponse,
  LiveStorageResponse,
  LoadTestStatusResponse,
  MigrationPreviewResponse,
  MigrationStatusResponse,
  OrderDetail,
  OrderSummary,
  OverviewResponse,
  PagedResponse,
  ProductItem,
  QueryCatalogEntry,
  QueryDefaults,
  QueryExecResult,
  RecommendationsResponse,
  ScalingResponse,
  SchemasResponse,
  ValidationResponse,
} from "@/api/types";
import type { DatasetKey, ModelKey } from "@/constants/theme";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `Erreur HTTP ${res.status}`;
    try {
      const json = (await res.json()) as { detail?: string };
      if (json.detail) detail = json.detail;
    } catch {
      // ignore parse failure
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  baseUrl: API_BASE,

  // Status & Schemas
  getStatus: (dataset: DatasetKey) => request<LiveStatusResponse>(`/api/status${qs({ dataset })}`),
  getSchemas: () => request<SchemasResponse>("/api/schemas"),
  getOverview: () => request<OverviewResponse>("/api/overview"),

  // E-commerce CRUD
  getCategories: (model: ModelKey, dataset: DatasetKey) =>
    request<{ items: CategoryItem[] }>(`/api/ecommerce/${model}/categories${qs({ dataset })}`),
  getClients: (model: ModelKey, dataset: DatasetKey, search?: string, statut?: string, page = 1, pageSize = 15) =>
    request<PagedResponse<ClientItem>>(
      `/api/ecommerce/${model}/clients${qs({ dataset, search, statut, page, page_size: pageSize })}`
    ),
  getClientDetail: (model: ModelKey, id: number, dataset: DatasetKey) =>
    request<ClientDetail>(`/api/ecommerce/${model}/clients/${id}${qs({ dataset })}`),
  createClient: (model: ModelKey, dataset: DatasetKey, payload: Partial<ClientItem>) =>
    request<ClientDetail>(`/api/ecommerce/${model}/clients${qs({ dataset })}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateClient: (model: ModelKey, id: number, dataset: DatasetKey, payload: Partial<ClientItem>) =>
    request<ClientDetail>(`/api/ecommerce/${model}/clients/${id}${qs({ dataset })}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteClient: (model: ModelKey, id: number, dataset: DatasetKey) =>
    request<{ deleted: boolean }>(`/api/ecommerce/${model}/clients/${id}${qs({ dataset })}`, {
      method: "DELETE",
    }),

  getProducts: (
    model: ModelKey,
    dataset: DatasetKey,
    search?: string,
    idCategorie?: number | null,
    lowStockOnly = false,
    page = 1,
    pageSize = 15
  ) =>
    request<PagedResponse<ProductItem>>(
      `/api/ecommerce/${model}/products${qs({
        dataset,
        search,
        id_categorie: idCategorie ?? undefined,
        low_stock_only: lowStockOnly ? "true" : undefined,
        page,
        page_size: pageSize,
      })}`
    ),
  createProduct: (model: ModelKey, dataset: DatasetKey, payload: Record<string, unknown>) =>
    request<ProductItem>(`/api/ecommerce/${model}/products${qs({ dataset })}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateProduct: (model: ModelKey, id: number, dataset: DatasetKey, payload: Record<string, unknown>) =>
    request<ProductItem>(`/api/ecommerce/${model}/products/${id}${qs({ dataset })}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  updateStock: (model: ModelKey, id: number, dataset: DatasetKey, quantite: number, seuilAlerte?: number) =>
    request<{ id_produit: number; quantite: number; seuil_alerte: number }>(
      `/api/ecommerce/${model}/stocks/${id}${qs({ dataset })}`,
      {
        method: "PATCH",
        body: JSON.stringify({ quantite, seuil_alerte: seuilAlerte }),
      }
    ),
  deleteProduct: (model: ModelKey, id: number, dataset: DatasetKey) =>
    request<{ deleted: boolean }>(`/api/ecommerce/${model}/products/${id}${qs({ dataset })}`, {
      method: "DELETE",
    }),

  getOrders: (
    model: ModelKey,
    dataset: DatasetKey,
    statut?: string,
    searchVille?: string,
    page = 1,
    pageSize = 15
  ) =>
    request<PagedResponse<OrderSummary>>(
      `/api/ecommerce/${model}/orders${qs({ dataset, statut, search_ville: searchVille, page, page_size: pageSize })}`
    ),
  getOrderDetail: (model: ModelKey, id: number, dataset: DatasetKey) =>
    request<OrderDetail>(`/api/ecommerce/${model}/orders/${id}${qs({ dataset })}`),
  createOrder: (model: ModelKey, dataset: DatasetKey, payload: Record<string, unknown>) =>
    request<OrderDetail>(`/api/ecommerce/${model}/orders${qs({ dataset })}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Migration & Validation
  previewMigration: (sourceMysqlDb: string, targetRefDb: string, targetEmbDb: string) =>
    request<MigrationPreviewResponse>(
      `/api/migration/preview${qs({ source_mysql_db: sourceMysqlDb, target_ref_db: targetRefDb, target_emb_db: targetEmbDb })}`
    ),
  startMigration: (payload: {
    source_mysql_db: string;
    target_ref_db: string;
    target_emb_db: string;
    targets: string[];
    batch_size: number;
    replace_existing: boolean;
    confirm_replace: boolean;
  }) =>
    request<MigrationStatusResponse>("/api/migration/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMigrationStatus: () => request<MigrationStatusResponse>("/api/migration/status"),
  validateMigration: (payload: {
    source_mysql_db: string;
    target_ref_db: string;
    target_emb_db: string;
    sample_size: number;
  }) =>
    request<ValidationResponse>("/api/migration/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Queries Lab
  getQueryCatalog: () => request<{ count: number; queries: QueryCatalogEntry[] }>("/api/lab/queries/catalog"),
  getQueryDefaults: (dataset: DatasetKey) => request<QueryDefaults>(`/api/lab/queries/defaults${qs({ dataset })}`),
  executeQuery: (payload: {
    query_id: string;
    model: ModelKey;
    dataset: DatasetKey;
    params: Record<string, unknown>;
    confirm_write: boolean;
    dry_run_rollback: boolean;
  }) =>
    request<QueryExecResult>("/api/lab/queries/execute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compareQuery: (payload: {
    query_id: string;
    models: ModelKey[];
    dataset: DatasetKey;
    params: Record<string, unknown>;
    confirm_write: boolean;
    dry_run_rollback: boolean;
  }) =>
    request<CompareQueryResponse>("/api/lab/queries/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Indexes & EXPLAIN
  getIndexes: (model: ModelKey, dataset: DatasetKey) =>
    request<IndexesResponse>(`/api/lab/indexes${qs({ model, dataset })}`),
  createIndex: (payload: {
    model: ModelKey;
    entity: string;
    index_name: string;
    fields: { field: string; direction: string }[];
    dataset: DatasetKey;
  }) =>
    request<{ created: boolean; name: string; duration_ms: number }>("/api/lab/indexes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  dropIndex: (model: ModelKey, entity: string, indexName: string, dataset: DatasetKey) =>
    request<{ dropped: boolean }>(`/api/lab/indexes${qs({ model, entity, index_name: indexName, dataset })}`, {
      method: "DELETE",
    }),
  runExplain: (payload: { model: ModelKey; query_id: string; dataset: DatasetKey; params?: Record<string, unknown> }) =>
    request<ExplainResult>("/api/lab/explain", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  compareIndexImpact: (payload: {
    model: ModelKey;
    query_id: string;
    entity: string;
    index_name: string;
    fields: { field: string; direction: string }[];
    dataset: DatasetKey;
    keep_index: boolean;
  }) =>
    request<CompareIndexResponse>("/api/lab/indexes/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Storage, Loadtest, Historical v2.0 & Recommendations
  getLiveStorage: (dataset: DatasetKey) => request<LiveStorageResponse>(`/api/lab/storage/live${qs({ dataset })}`),
  startLoadTest: (payload: {
    dataset: DatasetKey;
    models: ModelKey[];
    queries: string[];
    warmups: number;
    repetitions: number;
    confirm_large: boolean;
  }) =>
    request<LoadTestStatusResponse>("/api/lab/loadtest/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getLoadTestStatus: () => request<LoadTestStatusResponse>("/api/lab/loadtest/status"),
  getBenchmarks: (volume?: number, model?: ModelKey, queryId?: string) =>
    request<BenchmarkResponse>(`/api/benchmarks${qs({ volume, model, query_id: queryId })}`),
  getScaling: (metric = "mean_ms", model?: ModelKey, queryId?: string) =>
    request<ScalingResponse>(`/api/scaling${qs({ metric, model, query_id: queryId })}`),
  getRecommendations: () => request<RecommendationsResponse>("/api/lab/recommendations"),
};
