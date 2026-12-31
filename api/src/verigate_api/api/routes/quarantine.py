"""Quarantine sync and management endpoints (P0.5)."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from verigate_api.api.deps import require_admin_token, require_api_key
from verigate_api.db.models import QuarantineRule, Repository, TestCase, utc_now
from verigate_api.db.session import get_db
from verigate_api.schemas.repo import (
    QuarantineRuleCreate,
    QuarantineRuleItem,
    QuarantineRuleResponse,
    QuarantineSyncResponse,
)

router = APIRouter(tags=["quarantine"])


@router.get("/api/v1/quarantine", response_model=QuarantineSyncResponse)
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


@router.post(
    "/api/v1/repos/{repo_id}/quarantine",
    response_model=QuarantineRuleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_token)],
)
async def create_quarantine_rule(
    repo_id: uuid.UUID,
    payload: QuarantineRuleCreate,
    db: AsyncSession = Depends(get_db),
) -> QuarantineRuleResponse:
    tc_stmt = select(TestCase).where(
        TestCase.id == payload.test_case_id,
        TestCase.repo_id == repo_id,
    )
    tc = (await db.execute(tc_stmt)).scalar_one_or_none()
    if tc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="TestCase not found")

    now = utc_now()
    expires_at = now + timedelta(days=payload.ttl_days) if payload.ttl_days is not None else None

    existing_stmt = select(QuarantineRule).where(
        QuarantineRule.repo_id == repo_id,
        QuarantineRule.test_case_id == payload.test_case_id,
        QuarantineRule.status == "active",
    )
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()
    if existing is not None:
        existing.action = payload.action
        existing.reason = payload.reason
        existing.issue_url = payload.issue_url
        existing.expires_at = expires_at
        await db.commit()
        await db.refresh(existing)
        return QuarantineRuleResponse.model_validate(existing)

    rule = QuarantineRule(
        repo_id=repo_id,
        test_case_id=payload.test_case_id,
        status="active",
        reason=payload.reason,
        action=payload.action,
        issue_url=payload.issue_url,
        expires_at=expires_at,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return QuarantineRuleResponse.model_validate(rule)


@router.delete(
    "/api/v1/repos/{repo_id}/quarantine/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin_token)],
)
async def resolve_quarantine_rule(
    repo_id: uuid.UUID,
    rule_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    stmt = select(QuarantineRule).where(
        QuarantineRule.id == rule_id,
        QuarantineRule.repo_id == repo_id,
    )
    rule = (await db.execute(stmt)).scalar_one_or_none()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quarantine rule not found",
        )
    rule.status = "resolved"
    await db.commit()
