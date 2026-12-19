import { Menu, RefreshCw } from "lucide-react";
import { useLocation } from "react-router-dom";
import { DATASET_OPTIONS, type DatasetKey } from "@/constants/theme";
import { useApp } from "@/context/AppContext";

interface HeaderProps {
  onOpenMobile: () => void;
}

const PAGE_META: Record<string, { title: string; description: string }> = {
  "/": {
    title: "Tableau de bord & Migration",
    description: "Monitoring temps réel MySQL / MongoDB, migration, intégrité, schémas et gestion e-commerce",
  },
  "/comparison": {
    title: "Benchmark des 10 requêtes",
    description: "Exécution réelle Q1–Q10, comparaison multi-modèles, indexation et plans EXPLAIN",
  },
  "/scaling": {
    title: "Montée en charge & Recommandations",
    description: "Tests de charge contrôlés, évolution 10k / 100k / 1M, espace disque et matrice décisionnelle",
  },
};

export function Header({ onOpenMobile }: HeaderProps) {
  const location = useLocation();
  const { dataset, setDataset, status, statusLoading, refreshStatus } = useApp();
  const meta = PAGE_META[location.pathname] ?? PAGE_META["/"]!;

  const mysqlOk = status?.mysql.connected ?? false;
  const mongoOk = status?.mongodb.connected ?? false;

  return (
    <header className="sticky top-0 z-20 border-b border-[#263849] bg-[#080B12]/88 px-4 py-3 backdrop-blur-xl sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobile}
            className="rounded-lg border border-[#263849] bg-[#111C2A] p-2 text-[#EAF2FA] hover:border-[#00D9FF]/50 lg:hidden"
            aria-label="Ouvrir le menu"
          >
            <Menu className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h1 className="truncate text-base font-bold tracking-tight text-[#EAF2FA] sm:text-lg">
              {meta.title}
            </h1>
            <p className="truncate text-[11px] text-[#8FA3B8] sm:text-xs">{meta.description}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Selecteur global de volume */}
          <div className="flex items-center rounded-lg border border-[#263849] bg-[#0D1420] p-0.5">
            {DATASET_OPTIONS.map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => setDataset(opt.key as DatasetKey)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition-all ${
                  dataset === opt.key
                    ? "bg-[#00D9FF]/20 text-[#00D9FF] shadow-[0_0_10px_rgba(0,217,255,0.2)]"
                    : "text-[#8FA3B8] hover:text-[#EAF2FA]"
                }`}
              >
                {opt.short}
              </button>
            ))}
          </div>

          {/* Badges de connexion reels */}
          <div className="hidden items-center gap-1.5 sm:flex">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                mysqlOk
                  ? "border-[#3B82F6]/45 bg-[#3B82F6]/12 text-[#93C5FD]"
                  : "border-red-500/40 bg-red-500/10 text-red-300"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${mysqlOk ? "bg-[#3B82F6]" : "bg-red-500"}`} />
              MySQL
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                mongoOk
                  ? "border-[#22C55E]/45 bg-[#22C55E]/12 text-[#86EFAC]"
                  : "border-red-500/40 bg-red-500/10 text-red-300"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${mongoOk ? "bg-[#22C55E]" : "bg-red-500"}`} />
              MongoDB{status?.mongodb.is_primary ? " (RS)" : ""}
            </span>
          </div>

          <button
            type="button"
            onClick={() => void refreshStatus()}
            disabled={statusLoading}
            className="cyber-btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-medium"
            title="Actualiser l'état des bases"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#00D9FF] ${statusLoading ? "animate-spin" : ""}`} />
            <span className="hidden md:inline">Actualiser</span>
          </button>
        </div>
      </div>
    </header>
  );
}
