"""Phase 3 endpoints: ML Error Classifier, LLM Budget Guardrail, Self-Healing log (P2.1-P2.4)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.api.deps import require_admin_token, require_api_key
from verigate_api.db.models import Repository, SelfHealingAttempt
from verigate_api.db.session import get_db
from verigate_api.schemas.healing import (
    BudgetStatusResponse,
    ClassifyFailureRequest,
    ClassifyFailureResponse,
    SelfHealingAttemptResponse,
)
from verigate_api.services.classifier import classify_failure, extract_error_features
from verigate_api.services.guardrail import get_budget_status

router = APIRouter(tags=["self-healing"])


@router.post("/api/v1/classify", response_model=ClassifyFailureResponse)
async def classify_ci_failure(
    payload: ClassifyFailureRequest,
    _repo: Repository = Depends(require_api_key),
) -> ClassifyFailureResponse:
    features = extract_error_features(
        error_message=payload.error_message,
        stacktrace=payload.stacktrace,
        flaky_score=payload.flaky_score,
        changed_files_hit=payload.changed_files_hit,
        recent_fail_streak=payload.recent_fail_streak,
        duration_ms=payload.duration_ms,
        avg_duration_ms=payload.avg_duration_ms,
    )
    res = classify_failure(features)
    return ClassifyFailureResponse(
        label=res.label,
        confidence=res.confidence,
        probabilities=dict(res.probabilities),
        recommended_action=res.recommended_action,
        reasons=res.reasons,
    )


@router.get(
    "/api/v1/repos/{repo_id}/budget",
    response_model=BudgetStatusResponse,
    dependencies=[Depends(require_admin_token)],
)
async def get_repo_llm_budget(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> BudgetStatusResponse:
    repo = await db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    st = await get_budget_status(db, repo)
    return BudgetStatusResponse(
        usage_date=st.usage_date,
        tokens_used=st.tokens_used,
        token_limit=st.token_limit,
        cost_used_usd=st.cost_used_usd,
        cost_limit_usd=st.cost_limit_usd,
        allowed=st.allowed,
    )


@router.get(
    "/api/v1/repos/{repo_id}/healing-attempts",
    response_model=list[SelfHealingAttemptResponse],
    dependencies=[Depends(require_admin_token)],
)
async def list_healing_attempts(
    repo_id: uuid.UUID,
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[SelfHealingAttemptResponse]:
    stmt = (
        select(SelfHealingAttempt)
        .where(SelfHealingAttempt.repo_id == repo_id)
        .order_by(SelfHealingAttempt.created_at.desc())
        .limit(limit)
    )
    attempts = list((await db.execute(stmt)).scalars().all())
    return [SelfHealingAttemptResponse.model_validate(a) for a in attempts]
