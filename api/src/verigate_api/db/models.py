"""Core ORM models for VeriGate Control Plane (P0.1)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from verigate_api.db.base import Base, JSONBType


def utc_now() -> datetime:
    return datetime.now(UTC)


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    default_branch: Mapped[str] = mapped_column(String(128), nullable=False, default="main")
    settings: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    api_keys: Mapped[list["ApiKey"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    test_runs: Mapped[list["TestRun"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    repository: Mapped["Repository"] = relationship(back_populates="api_keys")


class TestRun(Base):
    __tablename__ = "test_runs"
    __table_args__ = (
        UniqueConstraint(
            "repo_id",
            "provider",
            "external_run_id",
            "job_name",
            name="uq_test_runs_idempotency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    branch: Mapped[str] = mapped_column(String(255), nullable=False)
    pr_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="github_actions")
    external_run_id: Mapped[str] = mapped_column(String(128), nullable=False)
    job_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    total_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    flaky_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quarantined_tests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_time_saved_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    coverage_summary: Mapped[dict | None] = mapped_column(JSONBType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    repository: Mapped["Repository"] = relationship(back_populates="test_runs")
    test_results: Mapped[list["TestResult"]] = relationship(
        back_populates="test_run", cascade="all, delete-orphan"
    )


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (UniqueConstraint("repo_id", "test_uid", name="uq_test_cases_repo_uid"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_uid: Mapped[str] = mapped_column(String(512), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    suite_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    framework: Mapped[str] = mapped_column(String(64), nullable=False, default="junit")
    flaky_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    repository: Mapped["Repository"] = relationship(back_populates="test_cases")
    test_results: Mapped[list["TestResult"]] = relationship(back_populates="test_case")
    quarantine_rules: Mapped[list["QuarantineRule"]] = relationship(back_populates="test_case")


class ErrorCluster(Base):
    __tablename__ = "error_clusters"
    __table_args__ = (
        UniqueConstraint("repo_id", "signature_hash", name="uq_error_clusters_repo_sig"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    signature_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    template: Mapped[str] = mapped_column(Text, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class TestResult(Base):
    __tablename__ = "test_results"
    __table_args__ = (Index("ix_test_results_case_created", "test_case_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    test_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False
    )
    error_cluster_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("error_clusters.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stacktrace: Mapped[str | None] = mapped_column(Text, nullable=True)
    was_quarantined: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    test_run: Mapped["TestRun"] = relationship(back_populates="test_results")
    test_case: Mapped["TestCase"] = relationship(back_populates="test_results")


class QuarantineRule(Base):
    __tablename__ = "quarantine_rules"
    __table_args__ = (
        Index(
            "uq_quarantine_active_case",
            "repo_id",
            "test_case_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    reason: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    action: Mapped[str] = mapped_column(String(32), nullable=False, default="xfail")
    issue_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    test_case: Mapped["TestCase"] = relationship(back_populates="quarantine_rules")


class TestFileEdge(Base):
    __tablename__ = "test_file_edges"
    __table_args__ = (
        UniqueConstraint(
            "repo_id",
            "test_case_id",
            "source_file",
            "edge_source",
            name="uq_test_file_edges_key",
        ),
        Index("ix_test_file_edges_repo_file", "repo_id", "source_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False
    )
    source_file: Mapped[str] = mapped_column(String(512), nullable=False)
    edge_source: Mapped[str] = mapped_column(String(32), nullable=False, default="dynamic_coverage")
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    test_case: Mapped["TestCase"] = relationship()


class FileDependency(Base):
    __tablename__ = "file_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "repo_id",
            "source_file",
            "imported_file",
            name="uq_file_dependencies_edge",
        ),
        Index("ix_file_dependencies_repo_imported", "repo_id", "imported_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    source_file: Mapped[str] = mapped_column(String(512), nullable=False)
    imported_file: Mapped[str] = mapped_column(String(512), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class LLMUsageLedger(Base):
    __tablename__ = "llm_usage_ledger"
    __table_args__ = (
        UniqueConstraint(
            "repo_id",
            "usage_date",
            "model_name",
            name="uq_llm_usage_repo_day_model",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usage_date: Mapped[str] = mapped_column(String(10), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    requests_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ErrorRCACache(Base):
    __tablename__ = "error_rca_cache"
    __table_args__ = (
        UniqueConstraint("repo_id", "signature_hash", name="uq_error_rca_cache_repo_sig"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    signature_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    rca_summary: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_patch: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_passes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draft_pr_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class SelfHealingAttempt(Base):
    __tablename__ = "self_healing_attempts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    repo_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("test_runs.id", ondelete="SET NULL"), nullable=True
    )
    test_case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("test_cases.id", ondelete="SET NULL"), nullable=True
    )
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(48), nullable=False)
    sandbox_passes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    anti_cheat_score: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    draft_pr_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    evidence_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
