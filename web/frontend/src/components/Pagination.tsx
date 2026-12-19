import { ChevronLeft, ChevronRight } from "lucide-react";

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}

export function Pagination({ page, pageSize, total, onChange }: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(total, page * pageSize);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#263849] pt-3 text-xs text-[#8FA3B8]">
      <span>
        Affichage <strong className="text-[#EAF2FA]">{start.toLocaleString("fr-FR")}</strong>–
        <strong className="text-[#EAF2FA]">{end.toLocaleString("fr-FR")}</strong> sur{" "}
        <strong className="text-[#EAF2FA]">{total.toLocaleString("fr-FR")}</strong>
      </span>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => onChange(Math.max(1, page - 1))}
          disabled={page <= 1}
          className="cyber-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 disabled:opacity-40"
        >
          <ChevronLeft className="h-3.5 w-3.5" /> Préc.
        </button>
        <span className="px-2 font-mono text-[11px] text-[#EAF2FA]">
          {page} / {totalPages.toLocaleString("fr-FR")}
        </span>
        <button
          type="button"
          onClick={() => onChange(Math.min(totalPages, page + 1))}
          disabled={page >= totalPages}
          className="cyber-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 disabled:opacity-40"
        >
          Suiv. <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
