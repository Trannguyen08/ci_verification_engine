"""Flaky leaderboard query endpoints (P0.4)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.api.deps import require_admin_token
from verigate_api.db.models import Repository, TestCase, TestResult
from verigate_api.db.session import get_db
from verigate_api.schemas.flaky import FlakyLeaderboardItem, FlakyLeaderboardResponse
from verigate_api.services.flaky import classify_flaky_score

router = APIRouter(
    prefix="/api/v1/repos",
    tags=["flaky"],
    dependencies=[Depends(require_admin_token)],
)


@router.get("/{repo_id}/flaky", response_model=FlakyLeaderboardResponse)
async def get_flaky_leaderboard(
    repo_id: uuid.UUID,
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> FlakyLeaderboardResponse:
    repo = await db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    stmt = (
        select(TestCase)
        .where(TestCase.repo_id == repo_id, TestCase.flaky_score >= min_score)
        .order_by(TestCase.flaky_score.desc(), TestCase.total_failures.desc())
        .limit(limit)
    )
    cases = list((await db.execute(stmt)).scalars().all())

    items: list[FlakyLeaderboardItem] = []
    for tc in cases:
        recent_stmt = (
            select(TestResult.status)
            .where(TestResult.test_case_id == tc.id)
            .order_by(TestResult.created_at.desc())
            .limit(10)
        )
        recent = list((await db.execute(recent_stmt)).scalars().all())
        items.append(
            FlakyLeaderboardItem(
                test_case_id=tc.id,
                test_uid=tc.test_uid,
                file_path=tc.file_path,
                framework=tc.framework,
                flaky_score=tc.flaky_score,
                classification=classify_flaky_score(tc.flaky_score),
                total_runs=tc.total_runs,
                total_failures=tc.total_failures,
                avg_duration_ms=tc.avg_duration_ms,
                last_seen_at=tc.last_seen_at,
                recent_statuses=recent,
            )
        )

    return FlakyLeaderboardResponse(repo_id=repo_id, items=items)
