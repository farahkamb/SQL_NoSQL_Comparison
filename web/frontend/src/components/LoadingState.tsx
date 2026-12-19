import { Loader2 } from "lucide-react";

export function LoadingState({ label = "Chargement des données..." }: { label?: string }) {
  return (
    <div className="cyber-panel-static flex items-center justify-center gap-3 px-6 py-12 text-xs text-[#8FA3B8]">
      <Loader2 className="h-5 w-5 animate-spin text-[#00D9FF]" />
      <span>{label}</span>
    </div>
  );
}
