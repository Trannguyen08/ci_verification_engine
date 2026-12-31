"""Pydantic schemas for Test Impact Analysis (P1.1, P1.2, P1.3)."""

from typing import Literal

from pydantic import BaseModel, Field


class CoverageMapItem(BaseModel):
    test_uid: str = Field(..., min_length=1, max_length=512)
    source_files: list[str] = Field(default_factory=list)
    framework: str = Field(default="pytest", min_length=1, max_length=64)


class CoverageMapUploadRequest(BaseModel):
    items: list[CoverageMapItem] = Field(default_factory=list)
    edge_source: Literal["dynamic_coverage", "static_ast"] = "dynamic_coverage"


class CoverageMapUploadResponse(BaseModel):
    upserted_edges: int
    test_cases_touched: int


class StaticGraphEdge(BaseModel):
    source_file: str = Field(..., min_length=1, max_length=512)
    imported_file: str = Field(..., min_length=1, max_length=512)


class StaticGraphUploadRequest(BaseModel):
    edges: list[StaticGraphEdge] = Field(default_factory=list)
    replace_existing: bool = False


class StaticGraphUploadResponse(BaseModel):
    upserted_edges: int


class PlanRequest(BaseModel):
    base_branch: str = Field(default="main", min_length=1, max_length=255)
    head_branch: str = Field(default="", max_length=255)
    commit_sha: str = Field(default="", max_length=64)
    changed_files: list[str] = Field(default_factory=list)
    framework: str | None = Field(default=None, max_length=64)
    require_full_on_main: bool = True
    max_depth: int = Field(default=4, ge=1, le=10)


class PlanResponse(BaseModel):
    mode: Literal["targeted", "full"]
    reason: str
    selected_tests: list[str] = Field(default_factory=list)
    excluded_quarantined: list[str] = Field(default_factory=list)
    total_known_tests: int = 0
    estimated_time_saved_ms: int = 0
    estimated_savings_pct: float = 0.0
