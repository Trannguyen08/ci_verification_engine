"""Pydantic schemas for Anti-Cheat Diff Policy Gate (P1.4)."""

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low"]


class FileDiffInput(BaseModel):
    path: str = Field(..., min_length=1, max_length=512)
    base_content: str = ""
    head_content: str = ""


class PolicyCheckRequest(BaseModel):
    files: list[FileDiffInput] = Field(default_factory=list)


class PolicyViolation(BaseModel):
    file: str
    line: int = 1
    rule_id: str
    severity: Severity
    explanation: str


class PolicyCheckResponse(BaseModel):
    passed: bool
    verification_score: int = Field(..., ge=0, le=100)
    scanned_test_files: int
    violations: list[PolicyViolation] = Field(default_factory=list)
