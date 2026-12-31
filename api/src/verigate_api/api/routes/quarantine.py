"""Quarantine sync endpoint for verigate-cli and runner plugins."""

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from verigate_api.api.deps import require_api_key
from verigate_api.db.models import QuarantineRule, Repository, utc_now
from verigate_api.db.session import get_db
from verigate_api.schemas.repo import QuarantineRuleItem, QuarantineSyncResponse

router = APIRouter(prefix="/api/v1/quarantine", tags=["quarantine"])


@router.get("", response_model=QuarantineSyncResponse)
async def list_active_quarantine_rules(
    repo: Repository = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
) -> QuarantineSyncResponse:
    now = utc_now()
    stmt = (
        select(QuarantineRule)
        .options(selectinload(QuarantineRule.test_case))
        .where(
            QuarantineRule.repo_id == repo.id,
            QuarantineRule.status == "active",
            or_(QuarantineRule.expires_at.is_(None), QuarantineRule.expires_at > now),
        )
    )
    result = await db.execute(stmt)
    rules = result.scalars().all()

    items = [
        QuarantineRuleItem(
            test_uid=rule.test_case.test_uid,
            action=rule.action,
            reason=rule.reason,
            flaky_score=rule.test_case.flaky_score,
            expires_at=rule.expires_at,
        )
        for rule in rules
        if rule.test_case is not None
    ]
    return QuarantineSyncResponse(
        repo=repo.full_name,
        generated_at=now,
        rules=items,
    )
