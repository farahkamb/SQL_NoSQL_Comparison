import { useCallback, useEffect, useState } from "react";
import { Gauge, Lock, Plus, SearchCheck, Trash2, Zap } from "lucide-react";
import { api } from "@/api/client";
import type {
  CompareIndexResponse,
  ExplainResult,
  IndexesResponse,
} from "@/api/types";
import { ConfirmModal } from "@/components/ConfirmModal";
import { LoadingState } from "@/components/LoadingState";
import {
  MODEL_COLORS,
  MODEL_LABELS,
  MODEL_ORDER,
  formatMsExact,
  type ModelKey,
} from "@/constants/theme";
import { useApp } from "@/context/AppContext";

const READ_QUERIES = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"];

export function IndexesPanel() {
  const { dataset, pushToast } = useApp();
  const [model, setModel] = useState<ModelKey>("mysql");
  const [indexesData, setIndexesData] = useState<IndexesResponse | null>(null);
  const [loading, setLoading] = useState(false);

  // Create index form
  const [entity, setEntity] = useState("commandes");
  const [indexName, setIndexName] = useState("idx_demo_statut");
  const [field, setField] = useState("statut");
  const [direction, setDirection] = useState("ASC");
  const [compareQueryId, setCompareQueryId] = useState("Q6");
  const [keepAfterCompare, setKeepAfterCompare] = useState(false);
  const [impactResult, setImpactResult] = useState<CompareIndexResponse | null>(null);
  const [impactLoading, setImpactLoading] = useState(false);

  // EXPLAIN
  const [explainQueryId, setExplainQueryId] = useState("Q4");
  const [explainResult, setExplainResult] = useState<ExplainResult | null>(null);
  const [explainLoading, setExplainLoading] = useState(false);

  const [dropTarget, setDropTarget] = useState<{ entity: string; name: string } | null>(null);

  const loadIndexes = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getIndexes(model, dataset);
      setIndexesData(res);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur chargement des index");
    } finally {
      setLoading(false);
    }
  }, [model, dataset, pushToast]);

  useEffect(() => {
    void loadIndexes();
  }, [loadIndexes]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.createIndex({
        model,
        entity,
        index_name: indexName,
        fields: [{ field, direction }],
        dataset,
      });
      pushToast("success", `Index '${res.name}' créé en ${res.duration_ms} ms.`);
      await loadIndexes();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Impossible de créer l'index");
    }
  };

  const handleDrop = async () => {
    if (!dropTarget) return;
    try {
      await api.dropIndex(model, dropTarget.entity, dropTarget.name, dataset);
      pushToast("success", `Index '${dropTarget.name}' supprimé.`);
      await loadIndexes();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Suppression refusée");
    } finally {
      setDropTarget(null);
    }
  };

  const handleExplain = async () => {
    setExplainLoading(true);
    try {
      const res = await api.runExplain({ model, query_id: explainQueryId, dataset });
      setExplainResult(res);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur EXPLAIN");
    } finally {
      setExplainLoading(false);
    }
  };

  const handleCompareImpact = async () => {
    setImpactLoading(true);
    try {
      const res = await api.compareIndexImpact({
        model,
        query_id: compareQueryId,
        entity,
        index_name: indexName,
        fields: [{ field, direction }],
        dataset,
        keep_index: keepAfterCompare,
      });
      setImpactResult(res);
      pushToast("success", `Comparaison avant/après terminée (${compareQueryId}).`);
      if (keepAfterCompare) await loadIndexes();
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Erreur comparaison avant/après");
    } finally {
      setImpactLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5 rounded-lg border border-[#263849] bg-[#0D1420] p-1">
          {MODEL_ORDER.map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setModel(m);
                setExplainResult(null);
                setImpactResult(null);
              }}
              className="rounded-md px-3 py-1.5 text-xs font-medium transition-all"
              style={
                model === m
                  ? {
                      backgroundColor: `${MODEL_COLORS[m]}26`,
                      border: `1px solid ${MODEL_COLORS[m]}88`,
                      color: "#EAF2FA",
                    }
                  : { border: "1px solid transparent", color: "#8FA3B8" }
              }
            >
              {MODEL_LABELS[m]}
            </button>
          ))}
        </div>
        <span className="font-mono text-xs text-[#8FA3B8]">
          Base : <strong className="text-[#00D9FF]">{indexesData?.database ?? "—"}</strong> ·{" "}
          {indexesData?.count ?? 0} index
        </span>
      </div>

      <div className="grid gap-5 xl:grid-cols-12">
        {/* Liste des index existants */}
        <div className="cyber-panel-static xl:col-span-7 p-4">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
            <Gauge className="h-4 w-4 text-[#00D9FF]" />
            Index existants ({MODEL_LABELS[model]})
          </h3>
          {loading ? (
            <LoadingState label="Lecture des index..." />
          ) : (
            <div className="max-h-96 overflow-auto rounded-xl border border-[#263849] bg-[#0D1420]">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 border-b border-[#263849] bg-[#0D1420] text-[10px] uppercase text-[#8FA3B8]">
                  <tr>
                    <th className="px-3 py-2">Entité</th>
                    <th className="px-3 py-2">Nom</th>
                    <th className="px-3 py-2">Champs</th>
                    <th className="px-3 py-2 text-right">Protection</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1C2A3B]">
                  {indexesData?.indexes.map((idx) => (
                    <tr key={`${idx.entity}-${idx.name}`} className="hover:bg-[#142235]">
                      <td className="px-3 py-2 font-mono text-[#00D9FF]">{idx.entity}</td>
                      <td className="px-3 py-2 font-mono text-[#EAF2FA]">
                        {idx.name}
                        {idx.unique && (
                          <span className="ml-1.5 rounded bg-[#FF9D42]/15 px-1.5 py-0.5 text-[9px] text-[#FF9D42]">
                            UNIQUE
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px] text-[#8FA3B8]">
                        {idx.fields.join(", ")}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {idx.is_essential ? (
                          <span className="inline-flex items-center gap-1 rounded bg-[#263849]/60 px-2 py-0.5 text-[10px] text-[#8FA3B8]">
                            <Lock className="h-2.5 w-2.5" /> Protégé
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setDropTarget({ entity: idx.entity, name: idx.name })}
                            className="inline-flex items-center gap-1 rounded border border-red-500/35 bg-red-500/10 px-2 py-0.5 text-[10px] text-red-300 hover:bg-red-500/20"
                          >
                            <Trash2 className="h-2.5 w-2.5" /> Supprimer
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Creation & Test avant / apres */}
        <div className="cyber-panel-static xl:col-span-5 p-4 space-y-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
            <Plus className="h-4 w-4 text-[#22C55E]" />
            Créer un index / Comparer avant-après
          </h3>
          <form onSubmit={(e) => void handleCreate(e)} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[11px] text-[#8FA3B8]">
                Table / Collection
                <input
                  required
                  value={entity}
                  onChange={(e) => setEntity(e.target.value)}
                  className="cyber-input mt-1 w-full px-2.5 py-1.5 font-mono text-xs"
                />
              </label>
              <label className="text-[11px] text-[#8FA3B8]">
                Nom de l&apos;index
                <input
                  required
                  value={indexName}
                  onChange={(e) => setIndexName(e.target.value)}
                  className="cyber-input mt-1 w-full px-2.5 py-1.5 font-mono text-xs"
                />
              </label>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <label className="col-span-2 text-[11px] text-[#8FA3B8]">
                Champ indexé
                <input
                  required
                  value={field}
                  onChange={(e) => setField(e.target.value)}
                  placeholder="ex: statut ou ville_livraison"
                  className="cyber-input mt-1 w-full px-2.5 py-1.5 font-mono text-xs"
                />
              </label>
              <label className="text-[11px] text-[#8FA3B8]">
                Ordre
                <select
                  value={direction}
                  onChange={(e) => setDirection(e.target.value)}
                  className="cyber-input mt-1 w-full px-2 py-1.5 text-xs"
                >
                  <option value="ASC">ASC</option>
                  <option value="DESC">DESC</option>
                </select>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button type="submit" className="cyber-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs">
                <Plus className="h-3.5 w-3.5 text-[#22C55E]" /> Créer l&apos;index
              </button>
              <select
                value={compareQueryId}
                onChange={(e) => setCompareQueryId(e.target.value)}
                className="cyber-input px-2 py-1.5 font-mono text-xs"
              >
                {READ_QUERIES.map((q) => (
                  <option key={q} value={q}>
                    {q}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={impactLoading}
                onClick={() => void handleCompareImpact()}
                className="cyber-btn-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
              >
                <Zap className="h-3.5 w-3.5" />
                {impactLoading ? "Test..." : "Avant / Après"}
              </button>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 text-[11px] text-[#8FA3B8]">
              <input
                type="checkbox"
                checked={keepAfterCompare}
                onChange={(e) => setKeepAfterCompare(e.target.checked)}
                className="accent-[#00D9FF]"
              />
              Conserver l&apos;index après le test avant/après
            </label>
          </form>

          {impactResult && (
            <div className="rounded-xl border border-[#00D9FF]/35 bg-[#0D1420] p-3 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#00D9FF]">
                  Impact mesuré ({impactResult.query_id} · {MODEL_LABELS[impactResult.model]})
                </span>
                {impactResult.gain_percent !== null && (
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-[11px] font-bold ${
                      impactResult.gain_percent >= 0
                        ? "bg-[#22C55E]/15 text-[#86EFAC]"
                        : "bg-[#FF9D42]/15 text-[#FED7AA]"
                    }`}
                  >
                    {impactResult.gain_percent >= 0 ? `-${impactResult.gain_percent}%` : `+${Math.abs(impactResult.gain_percent)}%`}
                  </span>
                )}
              </div>
              <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                <div className="rounded border border-[#263849] bg-[#080B12] p-2">
                  <div className="text-[10px] text-[#8FA3B8]">AVANT</div>
                  <div className="text-sm text-[#EAF2FA]">{formatMsExact(impactResult.before.duration_ms)}</div>
                  <div className="truncate text-[10px] text-[#7D94AC]">
                    {impactResult.before.indexes_used.join(", ") || "Full scan"}
                  </div>
                </div>
                <div className="rounded border border-[#00D9FF]/35 bg-[#080B12] p-2">
                  <div className="text-[10px] text-[#00D9FF]">APRÈS</div>
                  <div className="text-sm text-[#EAF2FA]">{formatMsExact(impactResult.after.duration_ms)}</div>
                  <div className="truncate text-[10px] text-[#7D94AC]">
                    {impactResult.after.indexes_used.join(", ") || "Full scan"}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* EXPLAIN / executionStats */}
      <div className="cyber-panel-static p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
              <SearchCheck className="h-4 w-4 text-[#FF9D42]" />
              Plan d&apos;exécution réel ({model === "mysql" ? "EXPLAIN FORMAT=JSON" : "explain('executionStats')"})
            </h3>
            <p className="text-xs text-[#8FA3B8]">
              Inspecte en direct les index utilisés, scans complets et documents/clés examinés.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={explainQueryId}
              onChange={(e) => setExplainQueryId(e.target.value)}
              className="cyber-input px-3 py-1.5 font-mono text-xs"
            >
              {READ_QUERIES.map((q) => (
                <option key={q} value={q}>
                  {q}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={explainLoading}
              onClick={() => void handleExplain()}
              className="cyber-btn-primary px-4 py-1.5 text-xs"
            >
              {explainLoading ? "Analyse..." : "Analyser EXPLAIN"}
            </button>
          </div>
        </div>

        {explainResult && (
          <div className="space-y-3 pt-2">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-3 text-xs">
                <div className="text-[10px] uppercase text-[#8FA3B8]">Scan complet</div>
                <div className={`mt-1 font-mono text-sm font-bold ${explainResult.has_full_scan ? "text-[#FF9D42]" : "text-[#22C55E]"}`}>
                  {explainResult.has_full_scan ? "OUI (FULL / COLLSCAN)" : "NON (INDEXÉ)"}
                </div>
              </div>
              <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-3 text-xs">
                <div className="text-[10px] uppercase text-[#8FA3B8]">Index utilisés</div>
                <div className="mt-1 truncate font-mono text-xs text-[#00D9FF]">
                  {explainResult.indexes_used.join(", ") || "Aucun"}
                </div>
              </div>
              <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-3 text-xs">
                <div className="text-[10px] uppercase text-[#8FA3B8]">
                  {model === "mysql" ? "Lignes estimées" : "Docs / clés examinés"}
                </div>
                <div className="mt-1 font-mono text-sm text-[#EAF2FA]">
                  {model === "mysql"
                    ? explainResult.estimated_rows_product?.toLocaleString("fr-FR") ?? "—"
                    : `${explainResult.docs_or_rows_examined?.toLocaleString("fr-FR") ?? "—"} / ${explainResult.keys_examined?.toLocaleString("fr-FR") ?? "—"}`}
                </div>
              </div>
              <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-3 text-xs">
                <div className="text-[10px] uppercase text-[#8FA3B8]">Temps moteur</div>
                <div className="mt-1 font-mono text-sm text-[#EAF2FA]">
                  {formatMsExact(explainResult.actual_exec_time_ms)}
                </div>
              </div>
            </div>

            <pre className="max-h-72 overflow-auto rounded-xl border border-[#263849] bg-[#080B12] p-3 font-mono text-[11px] text-[#B8CCE0]">
              {JSON.stringify(explainResult.raw_plan, null, 2)}
            </pre>
          </div>
        )}
      </div>

      <ConfirmModal
        open={dropTarget !== null}
        title="Supprimer l'index non essentiel"
        description={
          dropTarget
            ? `Supprimer l'index '${dropTarget.name}' sur '${dropTarget.entity}' (${MODEL_LABELS[model]}) ?`
            : ""
        }
        confirmLabel="Supprimer"
        danger
        onConfirm={() => void handleDrop()}
        onCancel={() => setDropTarget(null)}
      />
    </div>
  );
}
