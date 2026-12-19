import type { LucideIcon } from "lucide-react";

export interface TabOption<T extends string> {
  id: T;
  label: string;
  icon?: LucideIcon;
  badge?: string;
}

interface TabsProps<T extends string> {
  options: TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
}

export function Tabs<T extends string>({ options, value, onChange }: TabsProps<T>) {
  return (
    <div className="flex flex-wrap gap-1.5 rounded-xl border border-[#263849] bg-[#0D1420]/90 p-1">
      {options.map((opt) => {
        const active = opt.id === value;
        const Icon = opt.icon;
        return (
          <button
            key={opt.id}
            type="button"
            onClick={() => onChange(opt.id)}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-all ${
              active
                ? "bg-gradient-to-r from-[#00D9FF]/20 to-[#2587E8]/20 text-[#00D9FF] border border-[#00D9FF]/45 shadow-[0_0_14px_rgba(0,217,255,0.16)]"
                : "border border-transparent text-[#8FA3B8] hover:bg-[#162436] hover:text-[#EAF2FA]"
            }`}
          >
            {Icon && <Icon className="h-3.5 w-3.5" />}
            <span>{opt.label}</span>
            {opt.badge && (
              <span
                className={`rounded-full px-1.5 py-0.5 text-[10px] font-mono ${
                  active ? "bg-[#00D9FF]/20 text-[#00D9FF]" : "bg-[#1C2A3B] text-[#8FA3B8]"
                }`}
              >
                {opt.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
