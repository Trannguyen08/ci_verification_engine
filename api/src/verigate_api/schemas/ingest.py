"""Canonical ingestion schemas (P0.2)."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

ReportFormat = Literal["junit_xml", "pytest_json", "playwright_json", "coverage_xml"]
TestStatus = Literal["passed", "failed", "skipped", "xfailed", "error"]


class IngestMetadata(BaseModel):
    commit_sha: str = Field(..., min_length=4, max_length=64)
    branch: str = Field(..., min_length=1, max_length=255)
    pr_number: int | None = Field(default=None, ge=1)
    provider: str = Field(default="github_actions", min_length=1, max_length=64)
    external_run_id: str = Field(..., min_length=1, max_length=128)
    job_name: str = Field(default="default", min_length=1, max_length=255)
    framework: str = Field(default="junit", min_length=1, max_length=64)
    report_format: ReportFormat


class NormalizedTestResult(BaseModel):
    test_uid: str
    file_path: str | None = None
    suite_name: str | None = None
    status: TestStatus
    duration_ms: int = 0
    retry_attempt: int = 0
    error_message: str | None = None
    stacktrace: str | None = None
    was_quarantined: bool = False


class CoverageSummary(BaseModel):
    line_rate: float = 0.0
    branch_rate: float = 0.0
    lines_covered: int = 0
    lines_valid: int = 0
    files: list[str] = Field(default_factory=list)


class ParsedReport(BaseModel):
    results: list[NormalizedTestResult] = Field(default_factory=list)
    total_duration_ms: int = 0
    coverage: CoverageSummary | None = None


class IngestResponse(BaseModel):
    test_run_id: uuid.UUID
    status: str
    parsed_tests: int
    failed_tests: int
    idempotent_replay: bool = False
    coverage_summary: CoverageSummary | None = None
