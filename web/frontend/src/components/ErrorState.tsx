import { AlertTriangle, RefreshCw } from "lucide-react";

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="rounded-xl border border-red-500/40 bg-[#211018]/90 px-5 py-4 text-xs text-red-200">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <div>
            <div className="font-semibold text-red-200">Erreur de communication</div>
            <div className="mt-0.5 text-red-300/90">{message}</div>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="cyber-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-[11px]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Réessayer
          </button>
        )}
      </div>
    </div>
  );
}
