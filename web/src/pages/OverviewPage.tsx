import { KpiCard } from "../components/KpiCard";
import { TrendChart } from "../components/TrendChart";
import { formatDuration } from "../lib/api";
import type { RepoOverview, TestRunItem } from "../types/api";

interface OverviewPageProps {
  overview: RepoOverview | null;
  runs: TestRunItem[];
}

export function OverviewPage({ overview, runs }: OverviewPageProps) {
  if (!overview) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
        Select or register a repository in Onboarding to view CI verification metrics.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="CI Time Saved (TIA)"
          value={formatDuration(overview.total_time_saved_ms)}
          subtext={`Avg run duration: ${formatDuration(overview.avg_duration_ms)}`}
          accent="sky"
        />
        <KpiCard
          label="Pass Rate"
          value={`${overview.pass_rate_pct}%`}
          subtext={`${overview.total_runs} total recorded runs`}
          accent="emerald"
        />
        <KpiCard
          label="Active Flaky Tests"
          value={String(overview.active_flaky_count)}
          subtext="Flaky score >= 0.30"
          accent="amber"
        />
        <KpiCard
          label="Quarantined Tests"
          value={String(overview.active_quarantine_count)}
          subtext="Soft-failed / skipped in CI"
          accent="rose"
        />
      </div>

      <TrendChart points={overview.daily_trend} />

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
        <div className="border-b border-slate-800 px-4 py-3">
          <h3 className="text-sm font-medium text-slate-200">Recent CI Runs</h3>
        </div>
        {runs.length === 0 ? (
          <div className="p-6 text-center text-sm text-slate-500">No test runs ingested yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Branch / PR</th>
                  <th className="px-4 py-2.5">Job</th>
                  <th className="px-4 py-2.5">Tests</th>
                  <th className="px-4 py-2.5">Flaky / Q</th>
                  <th className="px-4 py-2.5">Duration</th>
                  <th className="px-4 py-2.5">Saved</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                {runs.map((run) => (
                  <tr key={run.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-2.5 font-mono text-xs">
                      <span className="text-slate-100">{run.branch}</span>
                      {run.pr_number && (
                        <span className="ml-2 rounded bg-sky-500/15 px-1.5 py-0.5 text-sky-300">
                          PR #{run.pr_number}
                        </span>
                      )}
                      <div className="text-[11px] text-slate-500">{run.commit_sha.slice(0, 7)}</div>
                    </td>
                    <td className="px-4 py-2.5 text-xs">{run.job_name}</td>
                    <td className="px-4 py-2.5 text-xs">
                      <span
                        className={
                          run.failed_tests > 0
                            ? "font-medium text-rose-400"
                            : "font-medium text-emerald-400"
                        }
                      >
                        {run.failed_tests > 0 ? `${run.failed_tests} failed` : "All passed"}
                      </span>
                      <span className="text-slate-500"> / {run.total_tests}</span>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-400">
                      {run.flaky_tests} flaky • {run.quarantined_tests} q
                    </td>
                    <td className="px-4 py-2.5 text-xs">{formatDuration(run.duration_ms)}</td>
                    <td className="px-4 py-2.5 text-xs text-sky-300">
                      {run.estimated_time_saved_ms > 0
                        ? formatDuration(run.estimated_time_saved_ms)
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
