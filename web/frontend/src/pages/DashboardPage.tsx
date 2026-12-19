import { useEffect, useState } from "react";
import {
  Database,
  HardDrive,
  Layers,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import {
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
import type { LiveStorageResponse } from "@/api/types";
import { CircularGauge } from "@/components/CircularGauge";
import { ErrorState } from "@/components/ErrorState";
import { LoadingState } from "@/components/LoadingState";
import { Tabs, type TabOption } from "@/components/Tabs";
import { EcommerceCrudPanel } from "@/components/dashboard/EcommerceCrudPanel";
import { MigrationPanel } from "@/components/dashboard/MigrationPanel";
import { SchemasPanel } from "@/components/dashboard/SchemasPanel";
import {
  MODEL_COLORS,
  MODEL_LABELS,
  MODEL_ORDER,
  formatMib,
  formatNumber,
} from "@/constants/theme";
import { useApp } from "@/context/AppContext";

type DashTab = "migration" | "ecommerce" | "schemas";

const DASH_TABS: TabOption<DashTab>[] = [
  { id: "migration", label: "Migration & Validation", icon: ShieldCheck },
  { id: "ecommerce", label: "Gestion E-commerce (CRUD)", icon: ShoppingBag },
  { id: "schemas", label: "Schémas de données", icon: Layers },
];

export function DashboardPage() {
  const { dataset, status, statusLoading, statusError, refreshStatus } = useApp();
  const [activeTab, setActiveTab] = useState<DashTab>("migration");
  const [storage, setStorage] = useState<LiveStorageResponse | null>(null);

  useEffect(() => {
    void api.getLiveStorage(dataset).then(setStorage).catch(() => setStorage(null));
  }, [dataset]);

  if (statusError && !status) {
    return <ErrorState message={statusError} onRetry={() => void refreshStatus()} />;
  }
  if (!status && statusLoading) {
    return <LoadingState label="Connexion aux moteurs MySQL et MongoDB..." />;
  }

  const mysqlCounts = status?.models.mysql.counts ?? {};
  const refCounts = status?.models.references.counts ?? {};
  const embCounts = status?.models.embedded.counts ?? {};
  const maxOrders = Math.max(
    1,
    mysqlCounts.commandes ?? 0,
    refCounts.commandes ?? 0,
    embCounts.commandes ?? 0
  );

  const storageChartData = storage
    ? MODEL_ORDER.map((m) => {
        const s = storage.models[m];
        return {
          model: MODEL_LABELS[m],
          Données: s?.data_mib ?? 0,
          Index: s?.index_mib ?? 0,
          "Logique BSON": s?.logical_size_mib ?? 0,
        };
      })
    : [];

  return (
    <div className="animate-fade-in space-y-5">
      {/* A. Etat des 3 bases de donnees */}
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {MODEL_ORDER.map((m) => {
          const info = status?.models[m];
          const ok = info?.connected ?? false;
          const color = MODEL_COLORS[m];
          const entityCount = (m === "mysql" ? info?.tables?.length : info?.collections?.length) ?? 0;
          return (
            <div key={m} className="cyber-panel relative overflow-hidden p-4">
              <div
                className="pointer-events-none absolute -right-8 -top-8 h-24 w-24 rounded-full blur-2xl opacity-25"
                style={{ backgroundColor: color }}
              />
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2.5">
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border"
                    style={{
                      borderColor: `${color}66`,
                      backgroundColor: `${color}1A`,
                      color,
                    }}
                  >
                    <Database className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <h2 className="truncate text-sm font-semibold text-[#EAF2FA]">{MODEL_LABELS[m]}</h2>
                    <div className="truncate font-mono text-[11px] text-[#8FA3B8]">
                      {info?.database ?? "—"}
                    </div>
                  </div>
                </div>
                <span
                  className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                    ok
                      ? "border-[#22C55E]/45 bg-[#22C55E]/12 text-[#86EFAC]"
                      : "border-red-500/45 bg-red-500/12 text-red-300"
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      ok ? "bg-[#22C55E] animate-pulse-soft" : "bg-red-500"
                    }`}
                  />
                  {ok ? "CONNECTÉ" : "HORS LIGNE"}
                </span>
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-[#1C2A3B] pt-3 text-center">
                <div>
                  <div className="font-mono text-sm font-bold text-[#EAF2FA]">
                    {formatNumber(info?.counts.clients)}
                  </div>
                  <div className="text-[10px] text-[#8FA3B8]">Clients</div>
                </div>
                <div>
                  <div className="font-mono text-sm font-bold text-[#EAF2FA]">
                    {formatNumber(info?.counts.produits)}
                  </div>
                  <div className="text-[10px] text-[#8FA3B8]">Produits</div>
                </div>
                <div>
                  <div className="font-mono text-sm font-bold" style={{ color }}>
                    {formatNumber(info?.counts.commandes)}
                  </div>
                  <div className="text-[10px] text-[#8FA3B8]">Commandes</div>
                </div>
              </div>

              <div className="mt-2.5 flex items-center justify-between text-[10px] text-[#7D94AC]">
                <span>
                  {entityCount} {m === "mysql" ? "tables" : "collections"}
                  {info?.counts_are_estimated ? " · estimé" : " · exact"}
                </span>
                <span>
                  {m === "mysql"
                    ? `Buffer ${status?.mysql.buffer_pool_mib ?? "—"} MiB`
                    : `WT ${status?.mongodb.cache_mib ?? "—"} MiB`}
                </span>
              </div>
              {info?.error && (
                <div className="mt-2 rounded border border-red-500/35 bg-red-500/10 px-2 py-1 text-[10px] text-red-300">
                  {info.error}
                </div>
              )}
            </div>
          );
        })}
      </section>

      {/* B. Volumetrie (indicateurs circulaires) + E. Espace disque live */}
      <section className="grid gap-4 xl:grid-cols-12">
        <div className="cyber-panel-static xl:col-span-7 p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
                <Sparkles className="h-4 w-4 text-[#00D9FF]" />
                Volumétrie temps réel ({dataset.toUpperCase()})
              </h3>
              <p className="text-xs text-[#8FA3B8]">
                Répartition des 5 entités clés sur MySQL (référentiel) et synchronisation MongoDB.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
            <CircularGauge
              value={Math.min(100, ((mysqlCounts.clients ?? 0) / Math.max(1, mysqlCounts.clients ?? 1)) * 100)}
              displayValue={formatNumber(mysqlCounts.clients)}
              label="Clients"
              sublabel={`Ref: ${formatNumber(refCounts.clients)}`}
              color="#00D9FF"
              size={104}
            />
            <CircularGauge
              value={Math.min(100, ((mysqlCounts.produits ?? 0) / Math.max(1, mysqlCounts.produits ?? 1)) * 100)}
              displayValue={formatNumber(mysqlCounts.produits)}
              label="Produits"
              sublabel={`Emb: ${formatNumber(embCounts.produits)}`}
              color="#2587E8"
              size={104}
            />
            <CircularGauge
              value={((refCounts.commandes ?? 0) / maxOrders) * 100}
              displayValue={formatNumber(mysqlCounts.commandes)}
              label="Commandes"
              sublabel={`Emb: ${formatNumber(embCounts.commandes)}`}
              color="#22C55E"
              size={104}
            />
            <CircularGauge
              value={
                mysqlCounts.lignes_commande
                  ? ((refCounts.lignes_commande ?? 0) / mysqlCounts.lignes_commande) * 100
                  : 0
              }
              displayValue={formatNumber(mysqlCounts.lignes_commande)}
              label="Lignes cmd"
              sublabel={`Ref: ${formatNumber(refCounts.lignes_commande)}`}
              color="#A78BFA"
              size={104}
            />
            <CircularGauge
              value={
                mysqlCounts.paiements
                  ? ((refCounts.paiements ?? 0) / mysqlCounts.paiements) * 100
                  : 0
              }
              displayValue={formatNumber(mysqlCounts.paiements)}
              label="Paiements"
              sublabel={`Emb: ${formatNumber(embCounts.paiements)}`}
              color="#FF9D42"
              size={104}
            />
          </div>

          <div className="mt-5 grid gap-2.5 border-t border-[#1C2A3B] pt-4 text-[11px] sm:grid-cols-3">
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] px-3 py-2">
              <div className="text-[#8FA3B8]">Total MySQL</div>
              <div className="mt-0.5 font-mono font-semibold text-[#93C5FD]">
                {formatNumber(Object.values(mysqlCounts).reduce((a, b) => a + b, 0))} lignes
              </div>
            </div>
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] px-3 py-2">
              <div className="text-[#8FA3B8]">Total Références</div>
              <div className="mt-0.5 font-mono font-semibold text-[#86EFAC]">
                {formatNumber(Object.values(refCounts).reduce((a, b) => a + b, 0))} docs
              </div>
            </div>
            <div className="rounded-lg border border-[#263849] bg-[#0D1420] px-3 py-2">
              <div className="text-[#8FA3B8]">Alignement commandes</div>
              <div className="mt-0.5 font-mono font-semibold text-[#00D9FF]">
                {mysqlCounts.commandes &&
                mysqlCounts.commandes === refCounts.commandes &&
                mysqlCounts.commandes === embCounts.commandes
                  ? "3/3 SYNCHRONISÉS"
                  : "À VÉRIFIER"}
              </div>
            </div>
          </div>
        </div>

        <div className="cyber-panel-static xl:col-span-5 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
                <HardDrive className="h-4 w-4 text-[#FF9D42]" />
                Espace disque réel ({dataset.toUpperCase()})
              </h3>
              <p className="text-[11px] text-[#8FA3B8]">InnoDB (non compressé) vs WiredTiger (Snappy)</p>
            </div>
            <div className="flex flex-wrap gap-2 font-mono text-[10px]">
              {storage &&
                MODEL_ORDER.map((m) => (
                  <span
                    key={m}
                    className="whitespace-nowrap rounded border border-[#263849] bg-[#0D1420] px-1.5 py-0.5"
                    style={{ color: MODEL_COLORS[m] }}
                  >
                    {formatMib(storage.models[m]?.total_disk_mib)}
                  </span>
                ))}
            </div>
          </div>

          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={storageChartData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="#1E2D40" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="model" tick={{ fill: "#8FA3B8", fontSize: 10 }} axisLine={{ stroke: "#263849" }} />
                <YAxis tick={{ fill: "#8FA3B8", fontSize: 10 }} axisLine={{ stroke: "#263849" }} unit=" MiB" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0D1420",
                    border: "1px solid #263849",
                    borderRadius: 8,
                    fontSize: 11,
                    color: "#EAF2FA",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Bar dataKey="Données" stackId="disk" fill="#2587E8" radius={[0, 0, 4, 4]} />
                <Bar dataKey="Index" stackId="disk" fill="#FF9D42" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Logique BSON" fill="#A78BFA" opacity={0.75} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2 text-[10px] leading-relaxed text-[#7D94AC]">
            MySQL InnoDB ne fournit pas de taille logique BSON équivalente : aucune valeur fictive n&apos;est tracée pour MySQL.
          </p>
        </div>
      </section>

      {/* Navigation par onglets internes : Migration / Validation, E-commerce CRUD, Schemas */}
      <Tabs options={DASH_TABS} value={activeTab} onChange={setActiveTab} />

      {activeTab === "migration" && <MigrationPanel />}
      {activeTab === "ecommerce" && <EcommerceCrudPanel />}
      {activeTab === "schemas" && <SchemasPanel />}
    </div>
  );
}
