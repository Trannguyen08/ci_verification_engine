import type { QuarantineItem } from "../types/api";

interface QuarantinePageProps {
  rules: QuarantineItem[];
  onUnquarantine: (ruleId: string) => Promise<void>;
  busyId: string | null;
}

export function QuarantinePage({ rules, onUnquarantine, busyId }: QuarantinePageProps) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h3 className="text-sm font-medium text-slate-200">Active Quarantine Rules</h3>
          <p className="text-xs text-slate-400">
            Synced automatically by `verigate quarantine sync` into pytest &amp; Playwright plugins.
          </p>
        </div>
        <span className="text-xs text-slate-400">{rules.length} active</span>
      </div>

      {rules.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No tests are currently quarantined.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Test UID</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Reason</th>
                <th className="px-4 py-2.5">Expires</th>
                <th className="px-4 py-2.5 text-right">Manage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 text-slate-300">
              {rules.map((rule) => (
                <tr key={rule.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-mono text-xs text-slate-100">{rule.test_uid}</td>
                  <td className="px-4 py-3">
                    <span className="rounded bg-sky-500/15 px-2 py-0.5 text-xs font-medium text-sky-300">
                      {rule.action}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{rule.reason}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">
                    {rule.expires_at ? new Date(rule.expires_at).toLocaleDateString() : "No TTL"}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      disabled={busyId === rule.id}
                      onClick={() => void onUnquarantine(rule.id)}
                      className="rounded-md bg-emerald-500/20 px-2.5 py-1 text-xs font-medium text-emerald-200 hover:bg-emerald-500/30 disabled:opacity-50"
                    >
                      {busyId === rule.id ? "Updating..." : "Un-quarantine"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
