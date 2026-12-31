import { formatDuration } from "../lib/api";
import type { FlakyItem } from "../types/api";

interface FlakyPageProps {
  items: FlakyItem[];
  quarantinedCaseIds: Set<string>;
  onQuarantine: (testCaseId: string, action: "xfail" | "skip") => Promise<void>;
  busyId: string | null;
}

export function FlakyPage({ items, quarantinedCaseIds, onQuarantine, busyId }: FlakyPageProps) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h3 className="text-sm font-medium text-slate-200">Flaky Leaderboard</h3>
          <p className="text-xs text-slate-400">
            Ranked by deterministic Flaky Score (same-commit flips + Wilson bound).
          </p>
        </div>
        <span className="text-xs text-slate-400">{items.length} test case(s)</span>
      </div>

      {items.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No test cases recorded for this repository yet.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Test Case</th>
                <th className="px-4 py-2.5">Score</th>
                <th className="px-4 py-2.5">Recent Runs</th>
                <th className="px-4 py-2.5">Avg Time</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 text-slate-300">
              {items.map((item) => {
                const isQuarantined = quarantinedCaseIds.has(item.test_case_id);
                const badgeClass =
                  item.flaky_score >= 0.7
                    ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                    : item.flaky_score >= 0.3
                      ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                      : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
                return (
                  <tr key={item.test_case_id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs text-slate-100">{item.test_uid}</div>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {item.framework} • {item.total_runs} runs ({item.total_failures} fails)
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${badgeClass}`}
                      >
                        {item.flaky_score.toFixed(2)}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1">
                        {item.recent_statuses.slice(0, 10).map((st, idx) => (
                          <span
                            key={idx}
                            title={st}
                            className={`h-2.5 w-2.5 rounded-full ${
                              st === "passed"
                                ? "bg-emerald-400"
                                : st === "failed" || st === "error"
                                  ? "bg-rose-400"
                                  : "bg-amber-400"
                            }`}
                          />
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {formatDuration(item.avg_duration_ms)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {isQuarantined ? (
                        <span className="rounded-md bg-slate-800 px-2.5 py-1 text-xs text-slate-400">
                          Quarantined
                        </span>
                      ) : (
                        <button
                          type="button"
                          disabled={busyId === item.test_case_id}
                          onClick={() => void onQuarantine(item.test_case_id, "xfail")}
                          className="rounded-md bg-amber-500/20 px-2.5 py-1 text-xs font-medium text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
                        >
                          {busyId === item.test_case_id ? "Saving..." : "Quarantine (xfail)"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
