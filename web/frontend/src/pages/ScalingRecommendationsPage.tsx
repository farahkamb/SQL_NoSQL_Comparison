import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Cpu,
  HardDrive,
  Play,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/api/client";
import type {
  LiveStorageResponse,
  LoadTestStatusResponse,
  RecommendationsResponse,
  ScalingResponse,
} from "@/api/types";
import { CircularGauge } from "@/components/CircularGauge";
import { ConfirmModal } from "@/components/ConfirmModal";
import { LoadingState } from "@/components/LoadingState";
import {
  MODEL_COLORS,
  MODEL_LABELS,
  MODEL_ORDER,
  formatMib,
  formatMsExact,
  type DatasetKey,
  type ModelKey,
} from "@/constants/theme";
import { useApp } from "@/context/AppContext";

const READ_QUERIES = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"];

export function ScalingRecommendationsPage() {
  const { pushToast } = useApp();

  // Config test de charge
  const [ltDataset, setLtDataset] = useState<DatasetKey>("10k");
  const [ltModels, setLtModels] = useState<ModelKey[]>(["mysql", "references", "embedded"]);
  const [ltQueries, setLtQueries] = useState<string[]>(["Q1", "Q2", "Q5", "Q7"]);
  const [warmups, setWarmups] = useState(1);
  const [repetitions, setRepetitions] = useState(5);
  const [confirmLargeOpen, setConfirmLargeOpen] = useState(false);

  const [ltStatus, setLtStatus] = useState<LoadTestStatusResponse | null>(null);

  // Analyse historique scaling v2.0 + recommandations + stockage
  const [scalingQuery, setScalingQuery] = useState("Q7");
  const [scalingData, setScalingData] = useState<ScalingResponse | null>(null);
  const [recs, setRecs] = useState<RecommendationsResponse | null>(null);
  const [storage1m, setStorage1m] = useState<LiveStorageResponse | null>(null);
  const [logScale, setLogScale] = useState(false);

  const loadAnalysis = useCallback(async () => {
    try {
      const [sc, rc, st] = await Promise.all([
        api.getScaling("mean_ms", undefined, scalingQuery),
        api.getRecommendations(),
        api.getLiveStorage("1m"),
      ]);
      setScalingData(sc);
      setRecs(rc);
      setStorage1m(st);
    } catch {
      // handled gracefully
    }
  }, [scalingQuery]);

  useEffect(() => {
    void loadAnalysis();
  }, [loadAnalysis]);

  const pollLoadTest = useCallback(async () => {
    try {
      const s = await api.getLoadTestStatus();
      setLtStatus(s);
      return s;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    void pollLoadTest();
  }, [pollLoadTest]);

  useEffect(() => {
    if (ltStatus?.status !== "running") return;
    const id = window.setInterval(() => {
      void pollLoadTest().then((s) => {
        if (s && s.status !== "running") {
          if (s.status === "completed") {
            pushToast("success", `Test de charge terminé (${s.completed_executions} exécutions, ${s.error_count} erreur).`);
          } else if (s.status === "failed") {
            pushToast("error", "Le test de charge a échoué.");
          }
        }
      });
    }, 900);
    return () => window.clearInterval(id);
  }, [ltStatus?.status, pollLoadTest, pushToast]);

  const startTest = async (confirmLarge: boolean) => {
    setConfirmLargeOpen(false);
    try {
      const s = await api.startLoadTest({
        dataset: ltDataset,
        models: ltModels,
        queries: ltQueries,
        warmups,
        repetitions,
        confirm_large: confirmLarge,
      });
      setLtStatus(s);
      pushToast("info", `Test de charge lancé sur ${ltDataset.toUpperCase()}.`);
    } catch (err) {
      pushToast("error", err instanceof Error ? err.message : "Impossible de lancer le test");
    }
  };

  const toggleArr = <T extends string>(arr: T[], item: T, setArr: (v: T[]) => void) => {
    if (arr.includes(item)) {
      if (arr.length > 1) setArr(arr.filter((x) => x !== item));
    } else {
      setArr([...arr, item]);
    }
  };

  // Formatage courbe scaling 10k -> 100k -> 1M
  const scalingChartData = useMemo(() => {
    const seriesList = scalingData?.data ?? [];
    if (seriesList.length === 0) return [];
    const vols = [10000, 100000, 1000000];
    return vols.map((v) => {
      const row: Record<string, string | number | null> = {
        volume: v === 10000 ? "10k" : v === 100000 ? "100k" : "1M",
      };
      MODEL_ORDER.forEach((m) => {
        const s = seriesList.find((x) => x.model === m);
        const pt = s?.points.find((p) => p.volume_orders === v);
        row[m] = pt?.value_ms ?? null;
      });
      return row;
    });
  }, [scalingData]);

  const diskChartData = useMemo(() => {
    if (!storage1m) return [];
    return MODEL_ORDER.map((m) => ({
      model: MODEL_LABELS[m],
      Données: storage1m.models[m]?.data_mib ?? 0,
      Index: storage1m.models[m]?.index_mib ?? 0,
    }));
  }, [storage1m]);

  const isRunning = ltStatus?.status === "running";

  return (
    <div className="animate-fade-in space-y-5">
      {/* A & B. Configuration du test de charge + Monitoring temps reel */}
      <section className="grid gap-5 xl:grid-cols-12">
        <div className="cyber-panel-static xl:col-span-7 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
                <Play className="h-4 w-4 text-[#00D9FF]" />
                Configuration d&apos;un test de charge contrôlé
              </h2>
              <p className="text-xs text-[#8FA3B8]">
                Exécution réelle sur vos bases locales (n&apos;écrase jamais les CSV historiques v2.0).
              </p>
            </div>
            <span className="rounded-full border border-[#263849] bg-[#0D1420] px-2.5 py-1 text-[10px] text-[#8FA3B8]">
              5M : expérimental (non acquis)
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-[11px] text-[#8FA3B8]">
              Volume
              <select
                value={ltDataset}
                onChange={(e) => setLtDataset(e.target.value as DatasetKey)}
                className="cyber-input mt-1 w-full px-3 py-2 text-xs"
              >
                <option value="10k">10 000 commandes</option>
                <option value="100k">100 000 commandes</option>
                <option value="1m">1 000 000 commandes (confirmation requise)</option>
              </select>
            </label>
            <label className="text-[11px] text-[#8FA3B8]">
              Warm-ups
              <input
                type="number"
                min={0}
                max={5}
                value={warmups}
                onChange={(e) => setWarmups(Number(e.target.value))}
                className="cyber-input mt-1 w-full px-3 py-2 font-mono text-xs"
              />
            </label>
            <label className="text-[11px] text-[#8FA3B8]">
              Répétitions
              <input
                type="number"
                min={1}
                max={30}
                value={repetitions}
                onChange={(e) => setRepetitions(Number(e.target.value))}
                className="cyber-input mt-1 w-full px-3 py-2 font-mono text-xs"
              />
            </label>
          </div>

          <div className="space-y-2 text-xs">
            <div className="text-[11px] text-[#8FA3B8]">Modèles</div>
            <div className="flex flex-wrap gap-2">
              {MODEL_ORDER.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => toggleArr(ltModels, m, setLtModels)}
                  className="rounded-full border px-3 py-1 text-[11px] font-medium"
                  style={{
                    borderColor: ltModels.includes(m) ? MODEL_COLORS[m] : "#263849",
                    backgroundColor: ltModels.includes(m) ? `${MODEL_COLORS[m]}22` : "#0D1420",
                    color: ltModels.includes(m) ? "#EAF2FA" : "#6D839A",
                  }}
                >
                  {MODEL_LABELS[m]}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2 text-xs">
            <div className="text-[11px] text-[#8FA3B8]">Requêtes de lecture (Q1–Q8)</div>
            <div className="flex flex-wrap gap-1.5">
              {READ_QUERIES.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => toggleArr(ltQueries, q, setLtQueries)}
                  className={`rounded-md border px-2.5 py-1 font-mono text-[11px] font-semibold ${
                    ltQueries.includes(q)
                      ? "border-[#00D9FF]/55 bg-[#00D9FF]/15 text-[#00D9FF]"
                      : "border-[#263849] bg-[#0D1420] text-[#8FA3B8]"
                  }`}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <span className="font-mono text-[11px] text-[#8FA3B8]">
              Total : {ltModels.length * ltQueries.length * repetitions} exécutions mesurées
            </span>
            <button
              type="button"
              disabled={isRunning}
              onClick={() => (ltDataset === "1m" ? setConfirmLargeOpen(true) : void startTest(false))}
              className="cyber-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
            >
              <Play className="h-3.5 w-3.5" />
              {isRunning ? "Test en cours..." : "Lancer le test"}
            </button>
          </div>
        </div>

        {/* Monitoring reel */}
        <div className="cyber-panel-static xl:col-span-5 p-5 flex flex-col justify-between gap-4">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
              <Cpu className="h-4 w-4 text-[#FF9D42]" />
              Monitoring temps réel
            </h3>
            <p className="text-[11px] text-[#8FA3B8]">
              Indicateurs réels issus du worker Python (aucune métrique simulée).
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-around gap-4 py-2">
            <CircularGauge
              value={ltStatus?.progress_percent ?? 0}
              displayValue={`${(ltStatus?.progress_percent ?? 0).toFixed(0)}%`}
              label="Progression"
              sublabel={ltStatus ? `${ltStatus.completed_executions}/${ltStatus.total_executions}` : "En attente"}
              color={ltStatus?.status === "failed" ? "#EF4444" : ltStatus?.status === "completed" ? "#22C55E" : "#00D9FF"}
              size={110}
            />
            <CircularGauge
              value={ltStatus?.host_ram_used_pct ?? 0}
              displayValue={ltStatus?.host_ram_used_pct !== null && ltStatus?.host_ram_used_pct !== undefined ? `${ltStatus.host_ram_used_pct}%` : "—"}
              label="RAM hôte"
              sublabel="psutil réel"
              color="#A78BFA"
              size={92}
            />
          </div>

          <div className="grid grid-cols-3 gap-2 text-center text-xs">
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-2">
              <div className="text-[10px] text-[#8FA3B8]">Statut</div>
              <div className="font-mono text-xs font-bold text-[#00D9FF]">{ltStatus?.status ?? "idle"}</div>
            </div>
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-2">
              <div className="text-[10px] text-[#8FA3B8]">Erreurs</div>
              <div className="font-mono text-xs font-bold text-[#FF9D42]">{ltStatus?.error_count ?? 0}</div>
            </div>
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] p-2">
              <div className="text-[10px] text-[#8FA3B8]">Durée</div>
              <div className="font-mono text-xs font-bold text-[#EAF2FA]">{ltStatus?.elapsed_seconds ?? 0} s</div>
            </div>
          </div>
        </div>
      </section>

      {/* C. Resultats du dernier test live */}
      {ltStatus && ltStatus.results.length > 0 && (
        <section className="cyber-panel-static p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#EAF2FA]">
            Résultats du test en direct ({ltStatus.dataset?.toUpperCase()} · {ltStatus.warmups}w / {ltStatus.repetitions}r)
          </h3>
          <div className="overflow-x-auto rounded-xl border border-[#263849] bg-[#0D1420]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#263849] text-[10px] uppercase text-[#8FA3B8]">
                <tr>
                  <th className="px-3 py-2">Requête</th>
                  <th className="px-3 py-2">Modèle</th>
                  <th className="px-3 py-2 text-right">Moyenne</th>
                  <th className="px-3 py-2 text-right">Médiane</th>
                  <th className="px-3 py-2 text-right">Min / Max</th>
                  <th className="px-3 py-2 text-right">P95</th>
                  <th className="px-3 py-2 text-right">P99</th>
                  <th className="px-3 py-2 text-right">Erreurs</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1C2A3B] font-mono">
                {ltStatus.results.map((r, i) => (
                  <tr key={i} className="hover:bg-[#142235]">
                    <td className="px-3 py-2 text-[#00D9FF]">{r.query_id}</td>
                    <td className="px-3 py-2 font-sans" style={{ color: MODEL_COLORS[r.model] }}>
                      {MODEL_LABELS[r.model]}
                    </td>
                    <td className="px-3 py-2 text-right">{formatMsExact(r.mean_ms)}</td>
                    <td className="px-3 py-2 text-right">{formatMsExact(r.median_ms)}</td>
                    <td className="px-3 py-2 text-right text-[11px] text-[#8FA3B8]">
                      {formatMsExact(r.min_ms)} / {formatMsExact(r.max_ms)}
                    </td>
                    <td className="px-3 py-2 text-right">{formatMsExact(r.p95_ms)}</td>
                    <td className="px-3 py-2 text-right">{formatMsExact(r.p99_ms)}</td>
                    <td className="px-3 py-2 text-right">{r.error_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* D. Analyse comparative v2.0 (Montee en charge 10k->100k->1M + Stockage 1M) */}
      <section className="grid gap-5 xl:grid-cols-12">
        <div className="cyber-panel-static xl:col-span-7 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
                <TrendingUp className="h-4 w-4 text-[#00D9FF]" />
                Évolution 10k → 100k → 1M (v2.0 réel)
              </h3>
              <p className="text-[11px] text-[#8FA3B8]">
                Temps moyen mesuré selon la volumétrie (protocole v2.0).
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={scalingQuery}
                onChange={(e) => setScalingQuery(e.target.value)}
                className="cyber-input px-2.5 py-1 font-mono text-xs"
              >
                {["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10"].map((q) => (
                  <option key={q} value={q}>
                    {q}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => setLogScale((s) => !s)}
                className="cyber-btn-secondary px-2.5 py-1 text-[11px]"
              >
                {logScale ? "LOG" : "LIN"}
              </button>
            </div>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={scalingChartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1C2C3E" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="volume" tick={{ fill: "#B8CCE0", fontSize: 11 }} />
                <YAxis
                  scale={logScale ? "log" : "auto"}
                  domain={logScale ? ["auto", "auto"] : [0, "auto"]}
                  tick={{ fill: "#8FA3B8", fontSize: 10 }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0A101B",
                    border: "1px solid #00D9FF55",
                    borderRadius: 10,
                    fontSize: 11,
                  }}
                  formatter={(v: number, name: string) => [formatMsExact(v), MODEL_LABELS[name as ModelKey] ?? name]}
                />
                <Legend formatter={(v: string) => MODEL_LABELS[v as ModelKey] ?? v} wrapperStyle={{ fontSize: 11 }} />
                {MODEL_ORDER.map((m) => (
                  <Line
                    key={m}
                    type="monotone"
                    dataKey={m}
                    stroke={MODEL_COLORS[m]}
                    strokeWidth={2.8}
                    dot={{ r: 4, fill: MODEL_COLORS[m] }}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          {scalingQuery === "Q4" && (
            <div className="flex items-start gap-2 rounded-lg border border-[#FF9D42]/45 bg-[#FF9D42]/10 p-2.5 text-[11px] text-[#FED7AA]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>
                Anomalie réelle à 1M : Q4 MongoDB Imbriqué = 207 985,95 ms (index non couvrant fetchant ~85 % de 793,69 MiB BSON sur un cache WiredTiger de 256 MiB).
              </span>
            </div>
          )}
        </div>

        <div className="cyber-panel-static xl:col-span-5 p-5 space-y-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
            <HardDrive className="h-4 w-4 text-[#A78BFA]" />
            Stockage physique à 1M commandes
          </h3>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={diskChartData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="#1C2C3E" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="model" tick={{ fill: "#8FA3B8", fontSize: 10 }} />
                <YAxis tick={{ fill: "#8FA3B8", fontSize: 10 }} unit=" MiB" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0A101B",
                    border: "1px solid #263849",
                    borderRadius: 8,
                    fontSize: 11,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Bar dataKey="Données" stackId="a" fill="#2587E8" />
                <Bar dataKey="Index" stackId="a" fill="#FF9D42" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
            {storage1m &&
              MODEL_ORDER.map((m) => (
                <div key={m} className="rounded-lg border border-[#263849] bg-[#0D1420] p-2">
                  <div className="font-sans text-[10px]" style={{ color: MODEL_COLORS[m] }}>
                    {MODEL_LABELS[m]}
                  </div>
                  <div className="mt-0.5 font-bold text-[#EAF2FA]">
                    {formatMib(storage1m.models[m]?.total_disk_mib)}
                  </div>
                </div>
              ))}
          </div>
        </div>
      </section>

      {/* E. Recommandations argumentees */}
      {!recs ? (
        <LoadingState label="Calcul des recommandations à partir des mesures v2.0..." />
      ) : (
        <section className="space-y-4">
          <div className="cyber-panel-static p-5">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
              <Award className="h-4 w-4 text-[#00D9FF]" />
              Synthèse par catégorie (calculée depuis {recs.source})
            </h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(recs.categories).map(([key, cat]) => (
                <div key={key} className="rounded-xl border border-[#263849] bg-[#0D1420] p-3.5">
                  <div className="text-[11px] text-[#8FA3B8]">{cat.label}</div>
                  {cat.winner && (
                    <div
                      className="mt-1.5 inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold"
                      style={{
                        backgroundColor: `${MODEL_COLORS[cat.winner]}22`,
                        color: MODEL_COLORS[cat.winner],
                        border: `1px solid ${MODEL_COLORS[cat.winner]}55`,
                      }}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {MODEL_LABELS[cat.winner]}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {recs.decision_matrix.map((card) => {
              const color = card.choice === "hybrid" ? "#00D9FF" : MODEL_COLORS[card.choice];
              return (
                <div
                  key={card.choice}
                  className="cyber-panel p-5 space-y-2.5"
                  style={{ borderColor: `${color}45` }}
                >
                  <h4 className="text-sm font-bold" style={{ color }}>
                    {card.title}
                  </h4>
                  <p className="text-xs leading-relaxed text-[#C7DAEC]">{card.summary}</p>
                  <ul className="space-y-1 text-[11px] text-[#86EFAC]">
                    {card.evidence.map((e, i) => (
                      <li key={i}>✓ {e}</li>
                    ))}
                  </ul>
                  <ul className="space-y-1 text-[11px] text-[#FED7AA]">
                    {card.limits.map((l, i) => (
                      <li key={i}>⚠ {l}</li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>

          <div className="rounded-xl border border-[#263849] bg-[#0D1420]/90 p-4 text-[11px] text-[#8FA3B8] space-y-1">
            <div className="font-semibold text-[#EAF2FA]">Limites méthodologiques &amp; transparence</div>
            {recs.caveats.map((c, i) => (
              <div key={i}>• {c}</div>
            ))}
          </div>
        </section>
      )}

      <ConfirmModal
        open={confirmLargeOpen}
        title="Confirmer le test de charge sur 1 000 000 commandes"
        description="Un test sur 1M commandes peut être coûteux en mémoire et en durée (notamment Q4 embedded). Confirmez-vous son lancement ?"
        confirmLabel="Lancer le test 1M"
        onConfirm={() => void startTest(true)}
        onCancel={() => setConfirmLargeOpen(false)}
      />
    </div>
  );
}
