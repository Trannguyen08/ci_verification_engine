"""Pydantic schemas for repositories, API keys, and quarantine sync."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RepoCreate(BaseModel):
    full_name: str = Field(..., min_length=3, max_length=255, examples=["owner/repo"])
    default_branch: str = Field(default="main", min_length=1, max_length=128)
    settings: dict = Field(default_factory=dict)
    initial_key_name: str = Field(default="default-ci", min_length=1, max_length=128)


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


class ApiKeyInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    revoked_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedResponse(BaseModel):
    key: ApiKeyInfo
    plaintext_key: str


class RepoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    default_branch: str
    settings: dict
    created_at: datetime


class RepoCreatedResponse(BaseModel):
    repo: RepoResponse
    api_key: ApiKeyInfo
    plaintext_key: str


class QuarantineRuleCreate(BaseModel):
    test_case_id: uuid.UUID
    action: str = Field(default="xfail", pattern="^(xfail|skip)$")
    reason: str = Field(default="manual", min_length=1, max_length=64)
    ttl_days: int | None = Field(default=14, ge=1, le=365)
    issue_url: str | None = Field(default=None, max_length=512)


class QuarantineRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    test_case_id: uuid.UUID
    status: str
    reason: str
    action: str
    issue_url: str | None = None
    expires_at: datetime | None = None
    created_at: datetime


class QuarantineRuleItem(BaseModel):
    test_uid: str
    action: str
    reason: str
    flaky_score: float
    expires_at: datetime | None = None


class QuarantineSyncResponse(BaseModel):
    repo: str
    generated_at: datetime
    rules: list[QuarantineRuleItem]
