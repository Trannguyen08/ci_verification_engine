import type {
  FlakyItem,
  QuarantineItem,
  Repo,
  RepoCreated,
  RepoOverview,
  TestRunItem,
} from "../types/api";

const STORAGE_URL_KEY = "verigate_api_url";
const STORAGE_TOKEN_KEY = "verigate_admin_token";

export function getApiBaseUrl(): string {
  return (
    localStorage.getItem(STORAGE_URL_KEY) ||
    import.meta.env.VITE_API_BASE_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

export function getAdminToken(): string {
  return localStorage.getItem(STORAGE_TOKEN_KEY) || "dev-admin-token";
}

export function saveConnectionSettings(url: string, token: string): void {
  localStorage.setItem(STORAGE_URL_KEY, url.replace(/\/+$/, ""));
  localStorage.setItem(STORAGE_TOKEN_KEY, token);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${getAdminToken()}`,
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  listRepos: () => request<Repo[]>("/api/v1/repos"),
  createRepo: (full_name: string, default_branch = "main") =>
    request<RepoCreated>("/api/v1/repos", {
      method: "POST",
      body: JSON.stringify({ full_name, default_branch }),
    }),
  getOverview: (repoId: string) => request<RepoOverview>(`/api/v1/repos/${repoId}/overview`),
  listRuns: (repoId: string) => request<TestRunItem[]>(`/api/v1/repos/${repoId}/runs?limit=25`),
  getFlakyLeaderboard: async (repoId: string): Promise<FlakyItem[]> => {
    const data = await request<{ repo_id: string; items: FlakyItem[] }>(
      `/api/v1/repos/${repoId}/flaky`
    );
    return data.items;
  },
  listQuarantine: (repoId: string) =>
    request<QuarantineItem[]>(`/api/v1/repos/${repoId}/quarantine`),
  quarantineTest: (repoId: string, testCaseId: string, action: "xfail" | "skip" = "xfail") =>
    request(`/api/v1/repos/${repoId}/quarantine`, {
      method: "POST",
      body: JSON.stringify({
        test_case_id: testCaseId,
        action,
        reason: "manual_dashboard",
        ttl_days: 14,
      }),
    }),
  unquarantineRule: (repoId: string, ruleId: string) =>
    request<void>(`/api/v1/repos/${repoId}/quarantine/${ruleId}`, {
      method: "DELETE",
    }),
};

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)}ms`;
  const sec = ms / 1000;
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const mins = Math.floor(sec / 60);
  const rem = Math.round(sec % 60);
  return `${mins}m ${rem}s`;
}
