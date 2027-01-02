"""Pydantic schemas for Phase 3 Classifier, Guardrail Budget, and Self-Healing (P2.1-P2.4)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ClassifyFailureRequest(BaseModel):
    error_message: str | None = None
    stacktrace: str | None = None
    flaky_score: float = Field(default=0.0, ge=0.0, le=1.0)
    changed_files_hit: bool = False
    recent_fail_streak: int = Field(default=1, ge=0)
    duration_ms: int = Field(default=0, ge=0)
    avg_duration_ms: float = Field(default=0.0, ge=0.0)


class ClassifyFailureResponse(BaseModel):
    label: str
    confidence: float
    probabilities: dict[str, float]
    recommended_action: str
    reasons: list[str]


class BudgetStatusResponse(BaseModel):
    usage_date: str
    tokens_used: int
    token_limit: int
    cost_used_usd: float
    cost_limit_usd: float
    allowed: bool


class SelfHealingAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    test_run_id: uuid.UUID | None = None
    test_case_id: uuid.UUID | None = None
    classification: str
    status: str
    sandbox_passes: int
    anti_cheat_score: int
    draft_pr_url: str | None = None
    evidence_markdown: str | None = None
    created_at: datetime
