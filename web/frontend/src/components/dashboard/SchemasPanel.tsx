import { useEffect, useState } from "react";
import { GitBranch, Key, Layers } from "lucide-react";
import { api } from "@/api/client";
import type { SchemasResponse } from "@/api/types";
import { LoadingState } from "@/components/LoadingState";
import { MODEL_COLORS, MODEL_LABELS, MODEL_ORDER, type ModelKey } from "@/constants/theme";

export function SchemasPanel() {
  const [schemas, setSchemas] = useState<SchemasResponse | null>(null);
  const [activeModel, setActiveModel] = useState<ModelKey>("mysql");

  useEffect(() => {
    void api.getSchemas().then(setSchemas).catch(() => setSchemas(null));
  }, []);

  if (!schemas) return <LoadingState label="Chargement des schémas..." />;
  const current = schemas[activeModel];

  return (
    <div className="cyber-panel-static p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-[#EAF2FA]">
            <Layers className="h-4 w-4 text-[#00D9FF]" />
            {current.title}
          </h3>
          <p className="mt-0.5 text-xs text-[#8FA3B8]">
            Moteur : {current.engine} · {current.entity_count} tables / collections
          </p>
        </div>

        <div className="flex gap-1.5 rounded-lg border border-[#263849] bg-[#0D1420] p-1">
          {MODEL_ORDER.map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setActiveModel(m)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-all ${
                activeModel === m
                  ? "text-[#EAF2FA]"
                  : "text-[#8FA3B8] hover:text-[#EAF2FA]"
              }`}
              style={
                activeModel === m
                  ? {
                      backgroundColor: `${MODEL_COLORS[m]}26`,
                      border: `1px solid ${MODEL_COLORS[m]}88`,
                    }
                  : { border: "1px solid transparent" }
              }
            >
              {MODEL_LABELS[m]}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {current.entities.map((ent) => (
          <div
            key={ent.name}
            className="rounded-xl border border-[#263849] bg-[#0D1420] p-3.5 transition-colors hover:border-[#00D9FF]/35"
          >
            <div className="mb-2 flex items-center justify-between border-b border-[#1C2A3B] pb-2">
              <span className="font-mono text-xs font-semibold text-[#EAF2FA]">{ent.name}</span>
              <span
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10px]"
                style={{
                  backgroundColor: `${MODEL_COLORS[activeModel]}20`,
                  color: MODEL_COLORS[activeModel],
                }}
              >
                <Key className="h-2.5 w-2.5" />
                {ent.pk}
              </span>
            </div>
            <ul className="space-y-1 font-mono text-[11px] text-[#B8CCE0]">
              {ent.fields.map((f) => (
                <li key={f} className="truncate" title={f}>
                  • {f}
                </li>
              ))}
            </ul>
            {ent.relations.length > 0 && (
              <div className="mt-2.5 space-y-1 border-t border-[#1C2A3B] pt-2 text-[10px] text-[#00D9FF]">
                {ent.relations.map((r) => (
                  <div key={r} className="flex items-center gap-1">
                    <GitBranch className="h-2.5 w-2.5 shrink-0" />
                    <span className="truncate">{r}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
