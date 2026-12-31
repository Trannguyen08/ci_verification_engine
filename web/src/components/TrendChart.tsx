import type { DailyTrendPoint } from "../types/api";

interface TrendChartProps {
  points: DailyTrendPoint[];
}

export function TrendChart({ points }: TrendChartProps) {
  if (points.length === 0) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-slate-800 text-sm text-slate-500">
        No daily CI trend data yet. Run your first `verigate ingest` to populate charts.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-medium text-slate-200">Daily Pass Rate (Last 14 Days)</h3>
        <span className="text-xs text-slate-400">{points.length} active day(s)</span>
      </div>
      <div className="flex h-36 items-end gap-2">
        {points.map((pt) => {
          const heightPct = Math.max(8, Math.min(100, pt.pass_rate_pct));
          const barColor =
            pt.pass_rate_pct >= 90
              ? "bg-emerald-500/80"
              : pt.pass_rate_pct >= 60
                ? "bg-amber-500/80"
                : "bg-rose-500/80";
          return (
            <div key={pt.date} className="flex flex-1 flex-col items-center gap-1.5">
              <div className="text-[10px] text-slate-400">{pt.pass_rate_pct}%</div>
              <div className="flex h-24 w-full items-end rounded-md bg-slate-800/60 p-0.5">
                <div
                  className={`w-full rounded ${barColor} transition-all`}
                  style={{ height: `${heightPct}%` }}
                  title={`${pt.date}: ${pt.runs} runs, ${pt.pass_rate_pct}% pass`}
                />
              </div>
              <span className="text-[10px] text-slate-500">{pt.date.slice(5)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
