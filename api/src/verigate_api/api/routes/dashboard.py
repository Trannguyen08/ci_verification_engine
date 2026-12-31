"""Dashboard query endpoints for VeriGate Web Control Center v1 (P1.5)."""

import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from verigate_api.api.deps import require_admin_token
from verigate_api.db.models import QuarantineRule, Repository, TestCase, TestRun, utc_now
from verigate_api.db.session import get_db
from verigate_api.schemas.dashboard import (
    DailyTrendPoint,
    QuarantineDashboardItem,
    RepoOverviewResponse,
    TestRunListItem,
)
from verigate_api.schemas.repo import RepoResponse

router = APIRouter(
    prefix="/api/v1/repos",
    tags=["dashboard"],
    dependencies=[Depends(require_admin_token)],
)


@router.get("", response_model=list[RepoResponse])
async def list_repositories(
    db: AsyncSession = Depends(get_db),
) -> list[RepoResponse]:
    stmt = select(Repository).order_by(Repository.created_at.desc())
    repos = list((await db.execute(stmt)).scalars().all())
    return [RepoResponse.model_validate(r) for r in repos]


@router.get("/{repo_id}/overview", response_model=RepoOverviewResponse)
async def get_repo_overview(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> RepoOverviewResponse:
    repo = await db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    runs = list(
        (
            await db.execute(
                select(TestRun)
                .where(TestRun.repo_id == repo_id)
                .order_by(TestRun.created_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )

    total_runs = len(runs)
    green_runs = sum(1 for r in runs if r.failed_tests == 0)
    pass_rate_pct = round((green_runs / total_runs) * 100.0, 1) if total_runs > 0 else 100.0
    total_saved = sum(r.estimated_time_saved_ms for r in runs)
    avg_dur = round(sum(r.duration_ms for r in runs) / total_runs, 1) if total_runs > 0 else 0.0

    flaky_cases = list(
        (
            await db.execute(
                select(TestCase.id).where(
                    TestCase.repo_id == repo_id,
                    TestCase.flaky_score >= 0.30,
                )
            )
        )
        .scalars()
        .all()
    )

    now = utc_now()
    active_q = list(
        (
            await db.execute(
                select(QuarantineRule.id).where(
                    QuarantineRule.repo_id == repo_id,
                    QuarantineRule.status == "active",
                    or_(QuarantineRule.expires_at.is_(None), QuarantineRule.expires_at > now),
                )
            )
        )
        .scalars()
        .all()
    )

    by_day: dict[str, list[TestRun]] = defaultdict(list)
    for r in runs:
        day_key = r.created_at.strftime("%Y-%m-%d")
        by_day[day_key].append(r)

    trend: list[DailyTrendPoint] = []
    for day in sorted(by_day.keys())[-14:]:
        day_runs = by_day[day]
        day_green = sum(1 for r in day_runs if r.failed_tests == 0)
        trend.append(
            DailyTrendPoint(
                date=day,
                runs=len(day_runs),
                pass_rate_pct=round((day_green / len(day_runs)) * 100.0, 1),
                avg_duration_ms=round(sum(r.duration_ms for r in day_runs) / len(day_runs), 1),
            )
        )

    return RepoOverviewResponse(
        repo_id=repo.id,
        full_name=repo.full_name,
        total_runs=total_runs,
        pass_rate_pct=pass_rate_pct,
        active_flaky_count=len(flaky_cases),
        active_quarantine_count=len(active_q),
        total_time_saved_ms=total_saved,
        avg_duration_ms=avg_dur,
        daily_trend=trend,
    )


@router.get("/{repo_id}/runs", response_model=list[TestRunListItem])
async def list_repo_runs(
    repo_id: uuid.UUID,
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[TestRunListItem]:
    stmt = (
        select(TestRun)
        .where(TestRun.repo_id == repo_id)
        .order_by(TestRun.created_at.desc())
        .limit(limit)
    )
    runs = list((await db.execute(stmt)).scalars().all())
    return [TestRunListItem.model_validate(r) for r in runs]


@router.get("/{repo_id}/quarantine", response_model=list[QuarantineDashboardItem])
async def list_repo_quarantine_rules(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[QuarantineDashboardItem]:
    now = utc_now()
    stmt = (
        select(QuarantineRule)
        .options(selectinload(QuarantineRule.test_case))
        .where(
            QuarantineRule.repo_id == repo_id,
            QuarantineRule.status == "active",
            or_(QuarantineRule.expires_at.is_(None), QuarantineRule.expires_at > now),
        )
        .order_by(QuarantineRule.created_at.desc())
    )
    rules = list((await db.execute(stmt)).scalars().all())
    return [
        QuarantineDashboardItem(
            id=rule.id,
            test_case_id=rule.test_case_id,
            test_uid=rule.test_case.test_uid,
            action=rule.action,
            reason=rule.reason,
            flaky_score=rule.test_case.flaky_score,
            expires_at=rule.expires_at,
            created_at=rule.created_at,
        )
        for rule in rules
        if rule.test_case is not None
    ]
