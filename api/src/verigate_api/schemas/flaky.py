"""Pydantic schemas for Flaky Detection Engine & Leaderboard (P0.4)."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class FlakyLeaderboardItem(BaseModel):
    test_case_id: uuid.UUID
    test_uid: str
    file_path: str | None = None
    framework: str
    flaky_score: float
    classification: str
    total_runs: int
    total_failures: int
    avg_duration_ms: float
    last_seen_at: datetime
    recent_statuses: list[str]


class FlakyLeaderboardResponse(BaseModel):
    repo_id: uuid.UUID
    items: list[FlakyLeaderboardItem]
