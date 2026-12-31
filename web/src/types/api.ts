export interface Repo {
  id: string;
  full_name: string;
  default_branch: string;
  settings: Record<string, unknown>;
  created_at: string;
}

export interface RepoCreated {
  repo: Repo;
  api_key: {
    id: string;
    name: string;
    prefix: string;
    created_at: string;
  };
  plaintext_key: string;
}

export interface DailyTrendPoint {
  date: string;
  runs: number;
  pass_rate_pct: number;
  avg_duration_ms: number;
}

export interface RepoOverview {
  repo_id: string;
  full_name: string;
  total_runs: number;
  pass_rate_pct: number;
  active_flaky_count: number;
  active_quarantine_count: number;
  total_time_saved_ms: number;
  avg_duration_ms: number;
  daily_trend: DailyTrendPoint[];
}

export interface TestRunItem {
  id: string;
  commit_sha: string;
  branch: string;
  pr_number: number | null;
  job_name: string;
  status: string;
  total_tests: number;
  failed_tests: number;
  flaky_tests: number;
  quarantined_tests: number;
  duration_ms: number;
  estimated_time_saved_ms: number;
  created_at: string;
}

export interface FlakyItem {
  test_case_id: string;
  test_uid: string;
  file_path: string | null;
  framework: string;
  flaky_score: number;
  classification: "confirmed_flaky" | "suspected_flaky" | "stable" | string;
  total_runs: number;
  total_failures: number;
  avg_duration_ms: number;
  last_seen_at: string;
  recent_statuses: string[];
}

export interface QuarantineItem {
  id: string;
  test_case_id: string;
  test_uid: string;
  action: "xfail" | "skip" | string;
  reason: string;
  flaky_score: number;
  expires_at: string | null;
  created_at: string;
}
