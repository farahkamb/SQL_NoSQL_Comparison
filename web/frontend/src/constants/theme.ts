export type ModelKey = "mysql" | "references" | "embedded";
export type DatasetKey = "10k" | "100k" | "1m";

export const MODEL_COLORS: Record<ModelKey, string> = {
  mysql: "#3B82F6",
  references: "#22C55E",
  embedded: "#A78BFA",
};

export const MODEL_LABELS: Record<ModelKey, string> = {
  mysql: "MySQL",
  references: "MongoDB Références",
  embedded: "MongoDB Imbriqué",
};

export const MODEL_SHORT_LABELS: Record<ModelKey, string> = {
  mysql: "MySQL",
  references: "Références",
  embedded: "Imbriqué",
};

export const MODEL_ORDER: ModelKey[] = ["mysql", "references", "embedded"];

export const UI_ACCENTS = {
  cyan: "#00D9FF",
  blue: "#2587E8",
  orange: "#FF9D42",
  violet: "#A78BFA",
  emerald: "#22C55E",
  danger: "#EF4444",
};

export const DATASET_OPTIONS: { key: DatasetKey; volume: number; label: string; short: string }[] = [
  { key: "10k", volume: 10000, label: "10 000 commandes", short: "10k" },
  { key: "100k", volume: 100000, label: "100 000 commandes", short: "100k" },
  { key: "1m", volume: 1000000, label: "1 000 000 commandes", short: "1M" },
];

export const METRIC_LABELS: Record<string, string> = {
  mean_ms: "Moyenne (ms)",
  median_ms: "Médiane (ms)",
  std_dev_ms: "Écart-type (ms)",
  min_ms: "Minimum (ms)",
  max_ms: "Maximum (ms)",
  p95_ms: "P95 (ms)",
  p99_ms: "P99 (ms)",
};

export const ORDER_STATUS_OPTIONS = [
  "EN_ATTENTE",
  "PAYEE",
  "EXPEDIEE",
  "LIVREE",
  "ANNULEE",
] as const;

export const PAYMENT_MODE_OPTIONS = ["CARTE", "VIREMENT", "ESPECES", "WALLET"] as const;

export function formatMs(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value >= 1000) {
    return `${(value / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} s`;
  }
  return `${value.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} ms`;
}

export function formatMsExact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ms`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("fr-FR");
}

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
}

export function formatMib(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} MiB`;
}
