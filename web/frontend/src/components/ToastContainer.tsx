import { AlertCircle, CheckCircle2, Info, X, AlertTriangle } from "lucide-react";
import { useApp } from "@/context/AppContext";

export function ToastContainer() {
  const { toasts, dismissToast } = useApp();
  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-[60] flex max-w-sm flex-col gap-2">
      {toasts.map((t) => {
        const style =
          t.kind === "success"
            ? "border-[#22C55E]/50 bg-[#0C1D19]/95 text-[#BBF7D0]"
            : t.kind === "error"
            ? "border-red-500/50 bg-[#221015]/95 text-red-200"
            : t.kind === "warn"
            ? "border-[#FF9D42]/50 bg-[#23180E]/95 text-[#FED7AA]"
            : "border-[#00D9FF]/50 bg-[#0C1B28]/95 text-[#BAE6FD]";
        const Icon =
          t.kind === "success"
            ? CheckCircle2
            : t.kind === "error"
            ? AlertCircle
            : t.kind === "warn"
            ? AlertTriangle
            : Info;
        return (
          <div
            key={t.id}
            className={`animate-fade-in flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs shadow-2xl backdrop-blur ${style}`}
          >
            <Icon className="mt-0.5 h-4 w-4 shrink-0" />
            <span className="flex-1 leading-relaxed">{t.message}</span>
            <button
              type="button"
              onClick={() => dismissToast(t.id)}
              className="opacity-70 hover:opacity-100"
              aria-label="Fermer la notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
