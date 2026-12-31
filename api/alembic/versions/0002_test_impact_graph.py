"""Add Test Impact Analysis graph tables (P1.1 & P1.2).

Revision ID: 0002_test_impact_graph
Revises: 0001_initial_schema
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_test_impact_graph"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "test_runs",
        sa.Column("estimated_time_saved_ms", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "test_file_edges",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "repo_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "test_case_id",
            sa.Uuid(),
            sa.ForeignKey("test_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_file", sa.String(length=512), nullable=False),
        sa.Column(
            "edge_source",
            sa.String(length=32),
            nullable=False,
            server_default="dynamic_coverage",
        ),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "repo_id",
            "test_case_id",
            "source_file",
            "edge_source",
            name="uq_test_file_edges_key",
        ),
    )
    op.create_index("ix_test_file_edges_repo_file", "test_file_edges", ["repo_id", "source_file"])

    op.create_table(
        "file_dependencies",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "repo_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_file", sa.String(length=512), nullable=False),
        sa.Column("imported_file", sa.String(length=512), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "repo_id",
            "source_file",
            "imported_file",
            name="uq_file_dependencies_edge",
        ),
    )
    op.create_index(
        "ix_file_dependencies_repo_imported",
        "file_dependencies",
        ["repo_id", "imported_file"],
    )


def downgrade() -> None:
    op.drop_table("file_dependencies")
    op.drop_table("test_file_edges")
    op.drop_column("test_runs", "estimated_time_saved_ms")
