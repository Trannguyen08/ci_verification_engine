"""Add Phase 3 self-healing, LLM guardrail ledger, and RCA cache tables (P2.1-P2.4).

Revision ID: 0003_phase3_self_healing
Revises: 0002_test_impact_graph
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase3_self_healing"
down_revision: str | None = "0002_test_impact_graph"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_usage_ledger",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "repo_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("usage_date", sa.String(length=10), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("requests_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "repo_id",
            "usage_date",
            "model_name",
            name="uq_llm_usage_repo_day_model",
        ),
    )
    op.create_index("ix_llm_usage_ledger_repo_id", "llm_usage_ledger", ["repo_id"])

    op.create_table(
        "error_rca_cache",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "repo_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("signature_hash", sa.String(length=64), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("rca_summary", sa.Text(), nullable=False),
        sa.Column("suggested_patch", sa.Text(), nullable=True),
        sa.Column("verified_passes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("draft_pr_url", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("repo_id", "signature_hash", name="uq_error_rca_cache_repo_sig"),
    )
    op.create_index("ix_error_rca_cache_repo_id", "error_rca_cache", ["repo_id"])

    op.create_table(
        "self_healing_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "repo_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "test_run_id",
            sa.Uuid(),
            sa.ForeignKey("test_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "test_case_id",
            sa.Uuid(),
            sa.ForeignKey("test_cases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("sandbox_passes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("anti_cheat_score", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("draft_pr_url", sa.String(length=512), nullable=True),
        sa.Column("evidence_markdown", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_self_healing_attempts_repo_id", "self_healing_attempts", ["repo_id"])


def downgrade() -> None:
    op.drop_table("self_healing_attempts")
    op.drop_table("error_rca_cache")
    op.drop_table("llm_usage_ledger")
