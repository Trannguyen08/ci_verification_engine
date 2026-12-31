import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./lib/api";
import { FlakyPage } from "./pages/FlakyPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { OverviewPage } from "./pages/OverviewPage";
import { QuarantinePage } from "./pages/QuarantinePage";
import type {
  FlakyItem,
  QuarantineItem,
  Repo,
  RepoOverview,
  TestRunItem,
} from "./types/api";

type Tab = "overview" | "flaky" | "quarantine" | "onboarding";

const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "flaky", label: "Flaky Leaderboard" },
  { id: "quarantine", label: "Quarantine" },
  { id: "onboarding", label: "Onboarding & Settings" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [repos, setRepos] = useState<Repo[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string>("");
  const [overview, setOverview] = useState<RepoOverview | null>(null);
  const [runs, setRuns] = useState<TestRunItem[]>([]);
  const [flakyItems, setFlakyItems] = useState<FlakyItem[]>([]);
  const [quarantineRules, setQuarantineRules] = useState<QuarantineItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadRepos = useCallback(async () => {
    setError(null);
    try {
      const list = await api.listRepos();
      setRepos(list);
      if (list.length > 0 && !list.some((r) => r.id === selectedRepoId)) {
        setSelectedRepoId(list[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to connect to VeriGate API");
    }
  }, [selectedRepoId]);

  const loadRepoData = useCallback(async (repoId: string) => {
    if (!repoId) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, runList, flaky, qRules] = await Promise.all([
        api.getOverview(repoId),
        api.listRuns(repoId),
        api.getFlakyLeaderboard(repoId),
        api.listQuarantine(repoId),
      ]);
      setOverview(ov);
      setRuns(runList);
      setFlakyItems(flaky);
      setQuarantineRules(qRules);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository metrics");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRepos();
  }, [loadRepos]);

  useEffect(() => {
    if (selectedRepoId) {
      void loadRepoData(selectedRepoId);
    }
  }, [selectedRepoId, loadRepoData]);

  const quarantinedCaseIds = useMemo(
    () => new Set(quarantineRules.map((r) => r.test_case_id)),
    [quarantineRules]
  );

  const handleQuarantine = async (testCaseId: string, action: "xfail" | "skip") => {
    if (!selectedRepoId) return;
    setBusyId(testCaseId);
    try {
      await api.quarantineTest(selectedRepoId, testCaseId, action);
      await loadRepoData(selectedRepoId);
    } finally {
      setBusyId(null);
    }
  };

  const handleUnquarantine = async (ruleId: string) => {
    if (!selectedRepoId) return;
    setBusyId(ruleId);
    try {
      await api.unquarantineRule(selectedRepoId, ruleId);
      await loadRepoData(selectedRepoId);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 font-mono text-sm font-bold text-sky-300 ring-1 ring-sky-500/40">
              VG
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight">VeriGate Control Center</h1>
              <p className="text-xs text-slate-400">
                CI Verification • Test Impact Analysis • Flaky Quarantine
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <select
              value={selectedRepoId}
              onChange={(e) => setSelectedRepoId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {repos.length === 0 ? (
                <option value="">No repositories</option>
              ) : (
                repos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.full_name}
                  </option>
                ))
              )}
            </select>
            <button
              type="button"
              onClick={() => void (selectedRepoId ? loadRepoData(selectedRepoId) : loadRepos())}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </div>

        <nav className="mx-auto flex max-w-6xl gap-1 px-6">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${
                tab === t.id
                  ? "border-sky-400 text-sky-300"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-6">
        {error && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            {error}
          </div>
        )}

        {tab === "overview" && <OverviewPage overview={overview} runs={runs} />}
        {tab === "flaky" && (
          <FlakyPage
            items={flakyItems}
            quarantinedCaseIds={quarantinedCaseIds}
            onQuarantine={handleQuarantine}
            busyId={busyId}
          />
        )}
        {tab === "quarantine" && (
          <QuarantinePage
            rules={quarantineRules}
            onUnquarantine={handleUnquarantine}
            busyId={busyId}
          />
        )}
        {tab === "onboarding" && <OnboardingPage onRepoCreated={loadRepos} />}
      </main>
    </div>
  );
}
