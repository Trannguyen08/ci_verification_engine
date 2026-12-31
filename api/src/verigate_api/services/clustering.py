"""Error signature clustering using Drain3 log template mining (P0.4)."""

import hashlib
import re
import uuid

from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.db.models import ErrorCluster, utc_now

_MASK_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
        ),
        "<UUID>",
    ),
    (
        re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"),
        "<TIMESTAMP>",
    ),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b\d+(?:\.\d+)?(?:ms|s|us|ns)\b"), "<DURATION>"),
    (re.compile(r"\bline \d+\b", re.IGNORECASE), "line <NUM>"),
    (re.compile(r":\d+:\d+\b"), ":<LINE>:<COL>"),
]

_miners: dict[uuid.UUID, TemplateMiner] = {}


def _get_miner(repo_id: uuid.UUID) -> TemplateMiner:
    miner = _miners.get(repo_id)
    if miner is None:
        cfg = TemplateMinerConfig()
        cfg.drain_sim_th = 0.5
        cfg.drain_depth = 4
        miner = TemplateMiner(config=cfg)
        _miners[repo_id] = miner
    return miner


def normalize_error_text(error_message: str | None, stacktrace: str | None) -> str:
    """Extract a concise, masked signature string from an error message / stacktrace."""
    raw = (error_message or "").strip()
    if not raw and stacktrace:
        lines = [ln.strip() for ln in stacktrace.splitlines() if ln.strip()]
        raw = lines[-1] if lines else ""
    if not raw:
        return "unknown error"

    masked = raw.splitlines()[0].strip()
    for pattern, repl in _MASK_PATTERNS:
        masked = pattern.sub(repl, masked)
    return re.sub(r"\s+", " ", masked).strip()


def mine_error_template(
    repo_id: uuid.UUID,
    error_message: str | None,
    stacktrace: str | None,
) -> tuple[str, str]:
    """Return (template, signature_hash) via Drain3 template mining."""
    normalized = normalize_error_text(error_message, stacktrace)
    miner = _get_miner(repo_id)
    result = miner.add_log_message(normalized)
    template = str(result.get("template_mined") or normalized)
    signature_hash = hashlib.sha256(template.encode("utf-8")).hexdigest()
    return template, signature_hash


async def cluster_error(
    db: AsyncSession,
    repo_id: uuid.UUID,
    error_message: str | None,
    stacktrace: str | None,
) -> ErrorCluster:
    """Find or create an ErrorCluster for a failed test result."""
    template, sig_hash = mine_error_template(repo_id, error_message, stacktrace)
    stmt = select(ErrorCluster).where(
        ErrorCluster.repo_id == repo_id,
        ErrorCluster.signature_hash == sig_hash,
    )
    cluster = (await db.execute(stmt)).scalar_one_or_none()
    now = utc_now()
    if cluster is None:
        cluster = ErrorCluster(
            repo_id=repo_id,
            signature_hash=sig_hash,
            template=template,
            occurrence_count=1,
            last_seen_at=now,
        )
        db.add(cluster)
        await db.flush()
    else:
        cluster.occurrence_count += 1
        cluster.last_seen_at = now
    return cluster
