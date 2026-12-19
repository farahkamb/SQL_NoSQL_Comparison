import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Code2,
  Gauge,
  Play,
  ShieldAlert,
  Trophy,
  XCircle,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/api/client";
import type {
  BenchmarkResponse,
  CompareQueryResponse,
  QueryCatalogEntry,
  QueryDefaults,
} from "@/api/types";
import { ConfirmModal } from "@/components/ConfirmModal";
import { LoadingState } from "@/components/LoadingState";
import { Tabs, type TabOption } from "@/components/Tabs";
import { IndexesPanel } from "@/components/benchmark/IndexesPanel";
import {
  DATASET_OPTIONS,
  METRIC_LABELS,
  MODEL_COLORS,
  MODEL_LABELS,
  MODEL_ORDER,
  ORDER_STATUS_OPTIONS,
  formatMs,
  formatMsExact,
  type ModelKey,
} from "@/constants/theme";
import { useApp } from "@/context/AppContext";

type CompTab = "queries" | "indexes";

const COMP_TABS: TabOption<CompTab>[] = [
  { id: "queries", label: "Exécution & comparaison Q1–Q10", icon: Activity, badge: "10" },
  { id: "indexes", label: "Index & plans EXPLAIN", icon: Gauge },
];

const TYPE_OPTIONS = [
  { value: "all", label: "Tous les types" },
  { value: "lecture", label: "Lecture" },
  { value: "jointure", label: "Jointure" },
  { value: "agregation", label: "Agrégation" },
  { value: "mise_a_jour", label: "Mise à jour" },
];

export function BenchmarkQueriesPage() {
  const { dataset, pushToast } = useApp();
  const [activeTab, setActiveTab] = useState<CompTab>("queries");

  const [catalog, setCatalog] = useState<QueryCatalogEntry[]>([]);
  const [defaults, setDefaults] = useState<QueryDefaults | null>(null);
  const [historical, setHistorical] = useState<BenchmarkResponse | null>(null);

  const [selectedQueryId, setSelectedQueryId] = useState("Q2");
  const [typeFilter, setTypeFilter] = useState("all");
  const [metric, setMetric] = useState<"mean_ms" | "median_ms" | "p95_ms" | "p99_ms">("mean_ms");
  const [logScale, setLogScale] = useState(true);
  const [chartType, setChartType] = useState<"area" | "bar">("area");
  const [selectedModels, setSelectedModels] = useState<ModelKey[]>(["mysql", "references", "embedded"]);
  const [dryRunRollback, setDryRunRollback] = useState(true);
  const [params, setParams] = useState<Record<string, string | number>>({});

  const [execResult, setExecResult] = useState<CompareQueryResponse | null>(null);
  const [executing, setExecuting] = useState(false);
  const [writeConfirmOpen, setWriteConfirmOpen] = useState(false);
  const [codeTab, setCodeTab] = useState<ModelKey>("mysql");

  const volumeInt = useMemo(
    () => DATASET_OPTIONS.find((d) => d.key === dataset)?.volume ?? 10000,
    [dataset]
  );

  useEffect(() => {
    void api.getQueryCatalog().then((res) => setCatalog(res.queries)).catch(() => {});
  }, []);

  useEffect(() => {
    void api
      .getQueryDefaults(dataset)
      .then((d) => {
        setDefaults(d);
        setParams({
          id_client: d.id_client,
          id_commande: d.id_commande,
          id_produit: d.id_produit,
          date_debut: d.date_debut,
          date_fin: d.date_fin,
          nouveau_statut: d.nouveau_statut,
          nouveau_prix: d.nouveau_prix,
          utilisateur: d.utilisateur,
        });
      })
      .catch(() => {});
    void api.getBenchmarks(volumeInt).then(setHistorical).catch(() => {});
  }, [dataset, volumeInt]);

  const filteredCatalog = useMemo(
    () => (typeFilter === "all" ? catalog : catalog.filter((q) => q.type === typeFilter)),
    [catalog, typeFilter]
  );

  const activeQuery = useMemo(
    () => catalog.find((q) => q.id === selectedQueryId) ?? catalog[0] ?? null,
    [catalog, selectedQueryId]
  );

  const toggleModel = (m: ModelKey) => {
    setSelectedModels((prev) =>
      prev.includes(m)
        ? prev.length > 1
          ? prev.filter((x) => x !== m)
          : prev
        : [...prev, m]
    );
  };

  const runLiveCompare = useCallback(
    async (confirmWrite: boolean) => {
      if (!activeQuery) return;
      setWriteConfirmOpen(false);
      setExecuting(true);
      try {
        const res = await api.compareQuery({
          query_id: activeQuery.id,
          models: selectedModels,
          dataset,
          params,
          confirm_write: confirmWrite,
          dry_run_rollback: dryRunRollback,
        });
        setExecResult(res);
        pushToast(
          "success",
          `${activeQuery.id} exécutée en direct sur ${selectedModels.length} modèle(s).`
        );
      } catch (err) {
        pushToast("error", err instanceof Error ? err.message : "Erreur d'exécution");
      } finally {
        setExecuting(false);
      }
    },
    [activeQuery, selectedModels, dataset, params, dryRunRollback, pushToast]
  );

  // Donnees du grand graphique central (v2.0 reel pour le volume actif)
  const overviewChartData = useMemo(() => {
    if (!historical) return [];
    const allowedIds = new Set(filteredCatalog.map((q) => q.id));
    const qIds = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10"].filter((id) =>
      allowedIds.size === 0 ? true : allowedIds.has(id)
    );
    return qIds.map((qid) => {
      const row: Record<string, string | number | null> = { query: qid };
      MODEL_ORDER.forEach((m) => {
        if (!selectedModels.includes(m)) return;
        const found = historical.data.find((d) => d.query_id === qid && d.model === m);
        const val = found ? (found[metric] as number | null) : null;
        row[m] = val !== null && val !== undefined ? (logScale && val <= 0 ? 0.01 : Number(val.toFixed(2))) : null;
      });
      return row;
    });
  }, [historical, filteredCatalog, selectedModels, metric, logScale]);

  const handleRunClick = () => {
    if (!activeQuery) return;
    if (activeQuery.mutates_data) {
      setWriteConfirmOpen(true);
    } else {
      void runLiveCompare(false);
    }
  };

  if (catalog.length === 0) {
    return <LoadingState label="Chargement du catalogue Q1–Q10..." />;
  }

  return (
    <div className="animate-fade-in space-y-5">
      <Tabs options={COMP_TABS} value={activeTab} onChange={setActiveTab} />

      {activeTab === "indexes" ? (
        <IndexesPanel />
      ) : (
        <div className="space-y-5">
          {/* Barre de filtres */}
          <div className="cyber-panel-static flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                className="cyber-input px-3 py-1.5 text-xs"
              >
                {TYPE_OPTIONS.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>

              <select
                value={metric}
                onChange={(e) => setMetric(e.target.value as typeof metric)}
                className="cyber-input px-3 py-1.5 text-xs"
              >
                {["mean_ms", "median_ms", "p95_ms", "p99_ms"].map((k) => (
                  <option key={k} value={k}>
                    {METRIC_LABELS[k]}
                  </option>
                ))}
              </select>

              <div className="flex rounded-lg border border-[#263849] bg-[#0D1420] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setChartType("area")}
                  className={`rounded px-2.5 py-1 ${
                    chartType === "area" ? "bg-[#00D9FF]/20 text-[#00D9FF]" : "text-[#8FA3B8]"
                  }`}
                >
                  Courbes
                </button>
                <button
                  type="button"
                  onClick={() => setChartType("bar")}
                  className={`rounded px-2.5 py-1 ${
                    chartType === "bar" ? "bg-[#00D9FF]/20 text-[#00D9FF]" : "text-[#8FA3B8]"
                  }`}
                >
                  Barres
                </button>
              </div>

              <button
                type="button"
                onClick={() => setLogScale((s) => !s)}
                className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium ${
                  logScale
                    ? "border-[#00D9FF]/45 bg-[#00D9FF]/15 text-[#00D9FF]"
                    : "border-[#263849] bg-[#0D1420] text-[#8FA3B8]"
                }`}
              >
                Échelle {logScale ? "LOG" : "LIN"}
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {MODEL_ORDER.map((m) => {
                const active = selectedModels.includes(m);
                return (
                  <button
                    key={m}
                    type="button"
                    onClick={() => toggleModel(m)}
                    className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-all"
                    style={{
                      borderColor: active ? `${MODEL_COLORS[m]}99` : "#263849",
                      backgroundColor: active ? `${MODEL_COLORS[m]}20` : "#0D1420",
                      color: active ? "#EAF2FA" : "#6D839A",
                    }}
                  >
                    <span className="h-2 w-2 rounded-full" style={{ backgroundColor: MODEL_COLORS[m] }} />
                    {MODEL_LABELS[m]}
                  </button>
                );
              })}
            </div>
          </div>

          {/* C. Grand graphique comparatif central lumineux */}
          <div className="cyber-panel-static p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-[#EAF2FA]">
                  Profil de latence comparatif v2.0 — {dataset.toUpperCase()} ({METRIC_LABELS[metric]})
                </h2>
                <p className="text-xs text-[#8FA3B8]">
                  Mesures réelles enregistrées (avec index de référence) · Cliquez une requête ci-dessous pour la relancer en direct.
                </p>
              </div>
              {dataset === "1m" && (
                <span className="rounded-full border border-[#FF9D42]/45 bg-[#FF9D42]/12 px-2.5 py-1 text-[10px] font-medium text-[#FED7AA]">
                  Protocole 1M : 2 warm-ups · 10 répétitions (P95 = P99 = max)
                </span>
              )}
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                {chartType === "area" ? (
                  <AreaChart data={overviewChartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                    <defs>
                      {MODEL_ORDER.map((m) => (
                        <linearGradient key={m} id={`grad-${m}`} x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={MODEL_COLORS[m]} stopOpacity={0.42} />
                          <stop offset="95%" stopColor={MODEL_COLORS[m]} stopOpacity={0.02} />
                        </linearGradient>
                      ))}
                    </defs>
                    <CartesianGrid stroke="#1C2C3E" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="query" tick={{ fill: "#B8CCE0", fontSize: 11 }} axisLine={{ stroke: "#263849" }} />
                    <YAxis
                      scale={logScale ? "log" : "auto"}
                      domain={logScale ? ["auto", "auto"] : [0, "auto"]}
                      tick={{ fill: "#8FA3B8", fontSize: 10 }}
                      axisLine={{ stroke: "#263849" }}
                      tickFormatter={(v: number) => (v >= 1000 ? `${(v / 1000).toFixed(0)}s` : `${v}`)}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0A101B",
                        border: "1px solid #00D9FF55",
                        borderRadius: 10,
                        fontSize: 11,
                        color: "#EAF2FA",
                      }}
                      formatter={(val: number, name: string) => [formatMsExact(val), MODEL_LABELS[name as ModelKey] ?? name]}
                    />
                    <Legend formatter={(v: string) => MODEL_LABELS[v as ModelKey] ?? v} wrapperStyle={{ fontSize: 11 }} />
                    {selectedModels.map((m) => (
                      <Area
                        key={m}
                        type="monotone"
                        dataKey={m}
                        stroke={MODEL_COLORS[m]}
                        strokeWidth={2.5}
                        fill={`url(#grad-${m})`}
                        activeDot={{ r: 5, strokeWidth: 0, fill: MODEL_COLORS[m] }}
                      />
                    ))}
                  </AreaChart>
                ) : (
                  <BarChart data={overviewChartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#1C2C3E" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="query" tick={{ fill: "#B8CCE0", fontSize: 11 }} axisLine={{ stroke: "#263849" }} />
                    <YAxis
                      scale={logScale ? "log" : "auto"}
                      domain={logScale ? ["auto", "auto"] : [0, "auto"]}
                      tick={{ fill: "#8FA3B8", fontSize: 10 }}
                      axisLine={{ stroke: "#263849" }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0A101B",
                        border: "1px solid #00D9FF55",
                        borderRadius: 10,
                        fontSize: 11,
                        color: "#EAF2FA",
                      }}
                      formatter={(val: number, name: string) => [formatMsExact(val), MODEL_LABELS[name as ModelKey] ?? name]}
                    />
                    <Legend formatter={(v: string) => MODEL_LABELS[v as ModelKey] ?? v} wrapperStyle={{ fontSize: 11 }} />
                    {selectedModels.map((m) => (
                      <Bar key={m} dataKey={m} fill={MODEL_COLORS[m]} radius={[4, 4, 0, 0]} />
                    ))}
                  </BarChart>
                )}
              </ResponsiveContainer>
            </div>
          </div>

          {/* A & B. Catalogue Q1-Q10 + Execution reelle cote a cote */}
          <div className="grid gap-5 xl:grid-cols-12">
            {/* Liste des requetes */}
            <div className="xl:col-span-4 space-y-2 xl:max-h-[560px] xl:overflow-y-auto xl:pr-1">
              {filteredCatalog.map((q) => {
                const isSelected = activeQuery?.id === q.id;
                return (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => {
                      setSelectedQueryId(q.id);
                      setExecResult(null);
                    }}
                    className={`w-full rounded-xl border p-3 text-left transition-all ${
                      isSelected
                        ? "border-[#00D9FF]/60 bg-gradient-to-r from-[#00D9FF]/14 to-[#111C2A] shadow-[0_0_16px_rgba(0,217,255,0.12)]"
                        : "border-[#263849] bg-[#111C2A]/85 hover:border-[#00D9FF]/35"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[#00D9FF]">{q.id}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          q.mutates_data
                            ? "bg-[#FF9D42]/15 text-[#FED7AA]"
                            : "bg-[#2587E8]/15 text-[#93C5FD]"
                        }`}
                      >
                        {q.type.replace("_", " ")}
                      </span>
                    </div>
                    <div className="mt-1 text-xs font-semibold text-[#EAF2FA]">{q.name}</div>
                    <div className="mt-0.5 line-clamp-2 text-[11px] text-[#8FA3B8]">{q.description}</div>
                  </button>
                );
              })}
            </div>

            {/* Panneau d'execution et code */}
            {activeQuery && (
              <div className="xl:col-span-8 space-y-4">
                <div className="cyber-panel-static p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="rounded-md bg-[#00D9FF]/15 px-2 py-0.5 font-mono text-xs font-bold text-[#00D9FF]">
                          {activeQuery.id}
                        </span>
                        <h3 className="text-base font-bold text-[#EAF2FA]">{activeQuery.name}</h3>
                      </div>
                      <p className="mt-1 text-xs text-[#8FA3B8]">{activeQuery.description}</p>
                      <p className="mt-1 text-[11px] text-[#00D9FF]/90">
                        Objectif métier : {activeQuery.business_goal}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={executing}
                      onClick={handleRunClick}
                      className="cyber-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {executing ? "Exécution..." : "Exécuter en direct"}
                    </button>
                  </div>

                  {/* Parametres dynamiques */}
                  {activeQuery.params.length > 0 && (
                    <div className="grid gap-2.5 rounded-xl border border-[#263849] bg-[#0D1420] p-3 sm:grid-cols-3">
                      {activeQuery.params.map((pName) => (
                        <label key={pName} className="space-y-1 text-[11px] text-[#8FA3B8]">
                          <span className="font-mono">{pName}</span>
                          {pName === "nouveau_statut" ? (
                            <select
                              value={String(params[pName] ?? "EXPEDIEE")}
                              onChange={(e) => setParams({ ...params, [pName]: e.target.value })}
                              className="cyber-input w-full px-2.5 py-1.5 text-xs"
                            >
                              {ORDER_STATUS_OPTIONS.map((s) => (
                                <option key={s} value={s}>{s}</option>
                              ))}
                            </select>
                          ) : (
                            <input
                              type={pName.startsWith("date_") ? "date" : pName === "utilisateur" ? "text" : "number"}
                              step={pName === "nouveau_prix" ? "0.01" : undefined}
                              value={String(params[pName] ?? defaults?.[pName as keyof QueryDefaults] ?? "")}
                              onChange={(e) => setParams({ ...params, [pName]: e.target.value })}
                              className="cyber-input w-full px-2.5 py-1.5 font-mono text-xs"
                            />
                          )}
                        </label>
                      ))}
                      {activeQuery.mutates_data && (
                        <label className="flex items-center gap-2 pt-4 text-[11px] text-[#FF9D42] sm:col-span-3">
                          <input
                            type="checkbox"
                            checked={dryRunRollback}
                            onChange={(e) => setDryRunRollback(e.target.checked)}
                            className="accent-[#FF9D42]"
                          />
                          <span>Mode sûr : annuler automatiquement la modification (rollback) après mesure</span>
                        </label>
                      )}
                    </div>
                  )}

                  {/* Onglets code SQL / Mongo Ref / Mongo Emb */}
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#8FA3B8]">
                        <Code2 className="h-3.5 w-3.5 text-[#00D9FF]" />
                        Code source des 3 implémentations
                      </span>
                      <div className="flex gap-1 rounded-lg border border-[#263849] bg-[#0D1420] p-0.5">
                        {MODEL_ORDER.map((m) => (
                          <button
                            key={m}
                            type="button"
                            onClick={() => setCodeTab(m)}
                            className="rounded px-2.5 py-1 text-[11px] font-medium"
                            style={
                              codeTab === m
                                ? { backgroundColor: `${MODEL_COLORS[m]}26`, color: "#EAF2FA" }
                                : { color: "#8FA3B8" }
                            }
                          >
                            {MODEL_LABELS[m]}
                          </button>
                        ))}
                      </div>
                    </div>
                    <pre className="max-h-48 overflow-auto rounded-xl border border-[#263849] bg-[#080B12] p-3 font-mono text-[11px] leading-relaxed text-[#C7DAEC]">
                      {codeTab === "mysql"
                        ? activeQuery.sql_code
                        : codeTab === "references"
                        ? activeQuery.mongo_ref_code
                        : activeQuery.mongo_emb_code}
                    </pre>
                  </div>
                </div>

                {/* Resultats reels cote a cote */}
                {execResult && (
                  <div className="cyber-panel-static p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        {execResult.fastest_model && (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#22C55E]/45 bg-[#22C55E]/15 px-3 py-1 text-xs font-semibold text-[#86EFAC]">
                            <Trophy className="h-3.5 w-3.5" />
                            Plus rapide : {MODEL_LABELS[execResult.fastest_model]}
                          </span>
                        )}
                        {execResult.equivalence && (
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                              execResult.equivalence.equivalent
                                ? "border-[#00D9FF]/45 bg-[#00D9FF]/12 text-[#00D9FF]"
                                : "border-red-500/45 bg-red-500/12 text-red-300"
                            }`}
                          >
                            {execResult.equivalence.equivalent ? (
                              <CheckCircle2 className="h-3.5 w-3.5" />
                            ) : (
                              <XCircle className="h-3.5 w-3.5" />
                            )}
                            Équivalence : {execResult.equivalence.equivalent ? "VALIDÉE" : "ÉCART DÉTECTÉ"}
                          </span>
                        )}
                        {execResult.dry_run_rollback && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-[#FF9D42]/45 bg-[#FF9D42]/12 px-2.5 py-1 text-[11px] text-[#FED7AA]">
                            <ShieldAlert className="h-3.5 w-3.5" /> Rollback effectué
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="grid gap-3 md:grid-cols-3">
                      {MODEL_ORDER.filter((m) => execResult.results[m]).map((m) => {
                        const r = execResult.results[m]!;
                        const isFastest = execResult.fastest_model === m;
                        const speedup = execResult.speedups_vs_fastest[m];
                        return (
                          <div
                            key={m}
                            className="flex flex-col rounded-xl border bg-[#0D1420] p-3"
                            style={{
                              borderColor: isFastest ? `${MODEL_COLORS[m]}` : "#263849",
                              boxShadow: isFastest ? `0 0 18px ${MODEL_COLORS[m]}28` : undefined,
                            }}
                          >
                            <div className="flex items-center justify-between border-b border-[#1C2A3B] pb-2">
                              <span className="text-xs font-semibold" style={{ color: MODEL_COLORS[m] }}>
                                {MODEL_LABELS[m]}
                              </span>
                              <span className="font-mono text-xs font-bold text-[#EAF2FA]">
                                {formatMs(r.duration_ms)}
                              </span>
                            </div>
                            <div className="mt-1.5 flex items-center justify-between text-[11px] text-[#8FA3B8]">
                              <span>{r.row_count} résultat(s)</span>
                              {speedup !== null && speedup !== undefined && (
                                <span className="font-mono text-[#00D9FF]">
                                  {speedup === 1 ? "×1 (réf)" : `×${speedup}`}
                                </span>
                              )}
                            </div>
                            {r.error ? (
                              <div className="mt-2 rounded border border-red-500/35 bg-red-500/10 p-2 text-[11px] text-red-300">
                                {r.error}
                              </div>
                            ) : (
                              <pre className="mt-2 max-h-44 flex-1 overflow-auto rounded-lg bg-[#080B12] p-2 font-mono text-[10px] text-[#B8CCE0]">
                                {JSON.stringify(r.rows.slice(0, 5), null, 2)}
                                {r.rows.length > 5 ? `\n... (+${r.row_count - 5} lignes)` : ""}
                              </pre>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={writeConfirmOpen}
        title={`Exécuter ${activeQuery?.id} (requête d'écriture)`}
        description={
          dryRunRollback
            ? `La requête ${activeQuery?.id} sera exécutée sur les modèles sélectionnés puis annulée automatiquement (rollback) après la mesure.`
            : `Attention : le mode rollback est désactivé. La requête ${activeQuery?.id} modifiera réellement les données sélectionnées.`
        }
        confirmLabel="Confirmer l'exécution"
        danger={!dryRunRollback}
        onConfirm={() => void runLiveCompare(true)}
        onCancel={() => setWriteConfirmOpen(false)}
      />
    </div>
  );
}
