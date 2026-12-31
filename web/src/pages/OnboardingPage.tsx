import { useState, type FormEvent } from "react";
import { api, getAdminToken, getApiBaseUrl, saveConnectionSettings } from "../lib/api";
import type { RepoCreated } from "../types/api";

interface OnboardingPageProps {
  onRepoCreated: () => Promise<void>;
}

export function OnboardingPage({ onRepoCreated }: OnboardingPageProps) {
  const [apiUrl, setApiUrl] = useState(getApiBaseUrl());
  const [adminToken, setAdminToken] = useState(getAdminToken());
  const [fullName, setFullName] = useState("");
  const [defaultBranch, setDefaultBranch] = useState("main");
  const [created, setCreated] = useState<RepoCreated | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleSaveSettings = (e: FormEvent) => {
    e.preventDefault();
    saveConnectionSettings(apiUrl, adminToken);
    void onRepoCreated();
  };

  const handleCreateRepo = async (e: FormEvent) => {
    e.preventDefault();
    if (!fullName.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api.createRepo(fullName.trim(), defaultBranch.trim() || "main");
      setCreated(res);
      setFullName("");
      await onRepoCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register repository");
    } finally {
      setSaving(false);
    }
  };

  const snippet = created
    ? `# 1. In your repository root:\nverigate init\n\n# 2. Add GitHub Actions Variable & Secret:\nVERIGATE_API_URL=${getApiBaseUrl()}\nVERIGATE_API_KEY=${created.plaintext_key}`
    : "";

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form
        onSubmit={handleCreateRepo}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5"
      >
        <div>
          <h3 className="text-sm font-medium text-slate-100">Register New Repository</h3>
          <p className="text-xs text-slate-400">
            Generate a repository API key and copy-paste onboarding instructions.
          </p>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-slate-400">Repository Full Name (owner/repo)</label>
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="my-org/my-service"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-slate-400">Default Branch</label>
          <input
            value={defaultBranch}
            onChange={(e) => setDefaultBranch(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
          />
        </div>

        {error && <p className="text-xs text-rose-400">{error}</p>}

        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
        >
          {saving ? "Registering..." : "Create Repository & API Key"}
        </button>

        {created && (
          <div className="space-y-2 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3">
            <div className="text-xs font-medium text-emerald-300">
              Registered {created.repo.full_name} — save this key now (shown once):
            </div>
            <pre className="overflow-x-auto rounded bg-slate-950 p-3 font-mono text-xs text-slate-200">
              {snippet}
            </pre>
          </div>
        )}
      </form>

      <form
        onSubmit={handleSaveSettings}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5"
      >
        <div>
          <h3 className="text-sm font-medium text-slate-100">Control Plane Connection</h3>
          <p className="text-xs text-slate-400">
            Configure the VeriGate API URL and admin token stored locally in your browser.
          </p>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-slate-400">API Base URL</label>
          <input
            value={apiUrl}
            onChange={(e) => setApiUrl(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-slate-400">Admin Bearer Token</label>
          <input
            type="password"
            value={adminToken}
            onChange={(e) => setAdminToken(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <button
          type="submit"
          className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-slate-700"
        >
          Save &amp; Reconnect
        </button>
      </form>
    </div>
  );
}
