interface KpiCardProps {
  label: string;
  value: string;
  subtext?: string;
  accent?: "emerald" | "amber" | "sky" | "rose";
}

const ACCENT_RING: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  emerald: "border-emerald-500/30 bg-emerald-500/5 text-emerald-300",
  amber: "border-amber-500/30 bg-amber-500/5 text-amber-300",
  sky: "border-sky-500/30 bg-sky-500/5 text-sky-300",
  rose: "border-rose-500/30 bg-rose-500/5 text-rose-300",
};

export function KpiCard({ label, value, subtext, accent = "sky" }: KpiCardProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</span>
        <span className={`h-2.5 w-2.5 rounded-full border ${ACCENT_RING[accent]}`} />
      </div>
      <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-50">{value}</div>
      {subtext && <p className="mt-1 text-xs text-slate-400">{subtext}</p>}
    </div>
  );
}
