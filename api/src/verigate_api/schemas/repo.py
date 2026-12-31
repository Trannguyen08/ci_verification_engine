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
