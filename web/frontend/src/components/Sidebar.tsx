import { NavLink } from "react-router-dom";
import { Activity, Database, LayoutDashboard, TrendingUp, X } from "lucide-react";
import { useApp } from "@/context/AppContext";

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS = [
  {
    to: "/",
    label: "Tableau de bord",
    subtitle: "Migration, intégrité & CRUD",
    icon: LayoutDashboard,
    end: true,
  },
  {
    to: "/comparison",
    label: "Benchmark des requêtes",
    subtitle: "Q1–Q10 live & indexation",
    icon: Activity,
    end: false,
  },
  {
    to: "/scaling",
    label: "Montée en charge",
    subtitle: "Charge, stockage & conseils",
    icon: TrendingUp,
    end: false,
  },
];

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const { status } = useApp();

  const mysqlUp = status?.mysql.connected ?? false;
  const mongoUp = status?.mongodb.connected ?? false;
  const rsName = status?.mongodb.replica_set;

  const content = (
    <div className="flex h-full flex-col bg-[#0A0F1A]/95 backdrop-blur-md border-r border-[#263849]">
      {/* Logo SQL vs NoSQL */}
      <div className="flex items-center justify-between border-b border-[#263849] px-4 py-4">
        <div className="flex items-center gap-3">
          <div className="relative flex h-10 w-10 items-center justify-center rounded-xl border border-[#00D9FF]/45 bg-gradient-to-br from-[#00D9FF]/20 via-[#2587E8]/20 to-[#A78BFA]/20 cyber-glow-cyan">
            <Database className="h-5 w-5 text-[#00D9FF]" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wide text-[#EAF2FA]">
              SQL <span className="text-[#00D9FF]">vs</span> NoSQL
            </div>
            <div className="text-[10px] font-medium uppercase tracking-widest text-[#8FA3B8]">
              MySQL · MongoDB
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-lg p-1.5 text-[#8FA3B8] hover:bg-[#162436] lg:hidden"
          aria-label="Fermer le menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation strictement limitee aux 3 pages principales */}
      <nav className="flex-1 space-y-1.5 px-3 py-5">
        <div className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-widest text-[#5F7891]">
          Navigation
        </div>
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-xl border px-3 py-3 transition-all ${
                  isActive
                    ? "border-[#00D9FF]/45 bg-gradient-to-r from-[#00D9FF]/15 via-[#2587E8]/10 to-transparent text-[#EAF2FA] shadow-[0_0_18px_rgba(0,217,255,0.12)]"
                    : "border-transparent text-[#8FA3B8] hover:border-[#263849] hover:bg-[#111C2A] hover:text-[#EAF2FA]"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border transition-colors ${
                      isActive
                        ? "border-[#00D9FF]/40 bg-[#00D9FF]/15 text-[#00D9FF]"
                        : "border-[#263849] bg-[#0D1420] text-[#8FA3B8] group-hover:text-[#00D9FF]"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="truncate text-xs font-semibold">{item.label}</div>
                    <div className="truncate text-[10px] text-[#7D94AC]">{item.subtitle}</div>
                  </div>
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Etat reel de connexion en bas de sidebar */}
      <div className="border-t border-[#263849] p-3.5 space-y-2">
        <div className="text-[10px] font-semibold uppercase tracking-widest text-[#5F7891]">
          Connexions en direct
        </div>

        <div className="flex items-center justify-between rounded-lg border border-[#263849] bg-[#0D1420] px-2.5 py-2">
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                mysqlUp ? "bg-[#3B82F6] shadow-[0_0_8px_#3B82F6] animate-pulse-soft" : "bg-red-500"
              }`}
            />
            <span className="text-xs font-medium text-[#EAF2FA]">MySQL</span>
          </div>
          <span className={`font-mono text-[10px] ${mysqlUp ? "text-[#93C5FD]" : "text-red-400"}`}>
            {mysqlUp ? status?.mysql.version ?? "OK" : "OFF"}
          </span>
        </div>

        <div className="flex items-center justify-between rounded-lg border border-[#263849] bg-[#0D1420] px-2.5 py-2">
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                mongoUp ? "bg-[#22C55E] shadow-[0_0_8px_#22C55E] animate-pulse-soft" : "bg-red-500"
              }`}
            />
            <span className="text-xs font-medium text-[#EAF2FA]">MongoDB</span>
          </div>
          <span className={`font-mono text-[10px] ${mongoUp ? "text-[#86EFAC]" : "text-red-400"}`}>
            {mongoUp ? (rsName ? `${rsName} · ${status?.mongodb.version ?? ""}` : status?.mongodb.version ?? "OK") : "OFF"}
          </span>
        </div>

        <div className="pt-1 text-center text-[10px] text-[#5F7891]">
          Kamboua Farah · Ibtissam Lakouairi
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop fixed sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{content}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70 backdrop-blur-sm" onClick={onCloseMobile} />
          <aside className="relative z-50 w-72 max-w-[85vw]">{content}</aside>
        </div>
      )}
    </>
  );
}
