import { Inbox } from "lucide-react";

export function EmptyState({
  title = "Aucune donnée",
  description = "Aucun résultat ne correspond aux critères sélectionnés.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="cyber-panel-static flex flex-col items-center justify-center gap-2 px-6 py-10 text-center">
      <Inbox className="h-7 w-7 text-[#5F7891]" />
      <div className="text-sm font-medium text-[#EAF2FA]">{title}</div>
      <div className="max-w-md text-xs text-[#8FA3B8]">{description}</div>
    </div>
  );
}
