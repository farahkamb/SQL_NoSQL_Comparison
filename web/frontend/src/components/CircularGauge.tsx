interface CircularGaugeProps {
  value: number; // 0..100
  label: string;
  sublabel?: string;
  displayValue: string;
  color?: string;
  size?: number;
}

export function CircularGauge({
  value,
  label,
  sublabel,
  displayValue,
  color = "#00D9FF",
  size = 112,
}: CircularGaugeProps) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  const strokeWidth = 8;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div className="flex flex-col items-center gap-2 text-center">
      <div className="relative flex items-center justify-center" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="#1C2A3B"
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{
              filter: `drop-shadow(0 0 6px ${color}80)`,
              transition: "stroke-dashoffset 0.65s ease-out",
            }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono text-sm font-semibold text-[#EAF2FA]">{displayValue}</span>
        </div>
      </div>
      <div>
        <div className="text-xs font-medium text-[#EAF2FA]">{label}</div>
        {sublabel && <div className="text-[11px] text-[#8FA3B8]">{sublabel}</div>}
      </div>
    </div>
  );
}
