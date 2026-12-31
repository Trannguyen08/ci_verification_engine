"""Pydantic schemas for Web Dashboard v1 API (P1.5)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DailyTrendPoint(BaseModel):
    date: str
    runs: int
    pass_rate_pct: float
    avg_duration_ms: float


class RepoOverviewResponse(BaseModel):
    repo_id: uuid.UUID
    full_name: str
    total_runs: int
    pass_rate_pct: float
    active_flaky_count: int
    active_quarantine_count: int
    total_time_saved_ms: int
    avg_duration_ms: float
    daily_trend: list[DailyTrendPoint]


class TestRunListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    commit_sha: str
    branch: str
    pr_number: int | None = None
    job_name: str
    status: str
    total_tests: int
    failed_tests: int
    flaky_tests: int
    quarantined_tests: int
    duration_ms: int
    estimated_time_saved_ms: int
    created_at: datetime


class QuarantineDashboardItem(BaseModel):
    id: uuid.UUID
    test_case_id: uuid.UUID
    test_uid: str
    action: str
    reason: str
    flaky_score: float
    expires_at: datetime | None = None
    created_at: datetime
