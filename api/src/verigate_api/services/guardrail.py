"""Cost & Token Guardrail + Error Fingerprint RCA Cache (P2.4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import ErrorRCACache, LLMUsageLedger, Repository, utc_now


class BudgetExceededError(Exception):
    """Raised when a repository exceeds its daily LLM token or USD budget."""


@dataclass(frozen=True)
class BudgetStatus:
    usage_date: str
    tokens_used: int
    token_limit: int
    cost_used_usd: float
    cost_limit_usd: float
    allowed: bool


def _today_str() -> str:
    return utc_now().strftime("%Y-%m-%d")


async def get_budget_status(
    db: AsyncSession,
    repo: Repository,
    additional_tokens: int = 0,
    additional_cost_usd: float = 0.0,
) -> BudgetStatus:
    today = _today_str()
    token_limit = int(repo.settings.get("llm_daily_token_limit", settings.llm_daily_token_limit))
    cost_limit = float(
        repo.settings.get("llm_daily_cost_usd_limit", settings.llm_daily_cost_usd_limit)
    )

    stmt = select(
        func.coalesce(func.sum(LLMUsageLedger.prompt_tokens + LLMUsageLedger.completion_tokens), 0),
        func.coalesce(func.sum(LLMUsageLedger.estimated_cost_usd), 0.0),
    ).where(
        LLMUsageLedger.repo_id == repo.id,
        LLMUsageLedger.usage_date == today,
    )
    row = (await db.execute(stmt)).one()
    tokens_used = int(row[0] or 0)
    cost_used = float(row[1] or 0.0)

    allowed = (tokens_used + additional_tokens <= token_limit) and (
        cost_used + additional_cost_usd <= cost_limit
    )
    return BudgetStatus(
        usage_date=today,
        tokens_used=tokens_used,
        token_limit=token_limit,
        cost_used_usd=round(cost_used, 6),
        cost_limit_usd=cost_limit,
        allowed=allowed,
    )


async def enforce_repo_budget(
    db: AsyncSession,
    repo: Repository,
    estimated_tokens: int = 0,
    estimated_cost_usd: float = 0.0,
) -> BudgetStatus:
    status = await get_budget_status(db, repo, estimated_tokens, estimated_cost_usd)
    if not status.allowed:
        raise BudgetExceededError(
            f"Daily LLM budget exceeded for {repo.full_name}: "
            f"tokens={status.tokens_used}/{status.token_limit}, "
            f"cost=${status.cost_used_usd:.4f}/${status.cost_limit_usd:.2f}"
        )
    return status


async def record_llm_usage(
    db: AsyncSession,
    repo_id: uuid.UUID,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    estimated_cost_usd: float,
) -> LLMUsageLedger:
    today = _today_str()
    stmt = select(LLMUsageLedger).where(
        LLMUsageLedger.repo_id == repo_id,
        LLMUsageLedger.usage_date == today,
        LLMUsageLedger.model_name == model_name,
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    now = utc_now()
    if entry is None:
        entry = LLMUsageLedger(
            repo_id=repo_id,
            usage_date=today,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=estimated_cost_usd,
            requests_count=1,
            updated_at=now,
        )
        db.add(entry)
    else:
        entry.prompt_tokens += prompt_tokens
        entry.completion_tokens += completion_tokens
        entry.estimated_cost_usd += estimated_cost_usd
        entry.requests_count += 1
        entry.updated_at = now
    await db.commit()
    await db.refresh(entry)
    return entry


async def get_cached_rca(
    db: AsyncSession,
    repo_id: uuid.UUID,
    signature_hash: str,
) -> ErrorRCACache | None:
    stmt = select(ErrorRCACache).where(
        ErrorRCACache.repo_id == repo_id,
        ErrorRCACache.signature_hash == signature_hash,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def save_cached_rca(
    db: AsyncSession,
    repo_id: uuid.UUID,
    signature_hash: str,
    classification: str,
    rca_summary: str,
    suggested_patch: str | None = None,
    verified_passes: int = 0,
    draft_pr_url: str | None = None,
) -> ErrorRCACache:
    existing = await get_cached_rca(db, repo_id, signature_hash)
    if existing is not None:
        existing.classification = classification
        existing.rca_summary = rca_summary
        if suggested_patch is not None:
            existing.suggested_patch = suggested_patch
        existing.verified_passes = verified_passes
        if draft_pr_url is not None:
            existing.draft_pr_url = draft_pr_url
        await db.commit()
        await db.refresh(existing)
        return existing

    entry = ErrorRCACache(
        repo_id=repo_id,
        signature_hash=signature_hash,
        classification=classification,
        rca_summary=rca_summary,
        suggested_patch=suggested_patch,
        verified_passes=verified_passes,
        draft_pr_url=draft_pr_url,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry
