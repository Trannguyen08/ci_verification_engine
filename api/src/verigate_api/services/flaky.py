"""Deterministic Flaky Detection Engine (P0.4): same-commit flips, flip-rate, Wilson score."""

import math
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.db.models import TestCase, TestResult, TestRun, utc_now
from verigate_api.services.clustering import cluster_error

FAIL_STATUSES = {"failed", "error"}
PASS_STATUSES = {"passed"}


@dataclass(frozen=True)
class HistoryPoint:
    commit_sha: str
    status: str
    duration_ms: int


@dataclass(frozen=True)
class FlakyMetrics:
    flaky_score: float
    classification: str
    same_commit_flips: int
    flip_rate: float
    wilson_lower_bound: float
    avg_duration_ms: float


def wilson_lower_bound(successes: int, total: int, z: float = 1.96) -> float:
    """Compute the lower bound of the Wilson score confidence interval."""
    if total <= 0 or successes <= 0:
        return 0.0
    p = min(1.0, successes / total)
    z2 = z * z
    denom = 1.0 + z2 / total
    center = p + z2 / (2.0 * total)
    margin = z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)
    return max(0.0, (center - margin) / denom)


def classify_flaky_score(score: float) -> str:
    if score >= 0.70:
        return "confirmed_flaky"
    if score >= 0.30:
        return "suspected_flaky"
    return "stable"


def compute_flaky_metrics(history: list[HistoryPoint]) -> FlakyMetrics:
    """Compute deterministic flaky score and EWMA duration from chronological history."""
    if not history:
        return FlakyMetrics(0.0, "stable", 0, 0.0, 0.0, 0.0)

    # EWMA duration across all recorded runs
    alpha = 0.3
    ewma = float(history[0].duration_ms)
    for point in history[1:]:
        ewma = alpha * float(point.duration_ms) + (1.0 - alpha) * ewma

    # Filter to decisive pass/fail outcomes
    decisive = [p for p in history if p.status in PASS_STATUSES or p.status in FAIL_STATUSES]
    if not decisive:
        return FlakyMetrics(0.0, "stable", 0, 0.0, 0.0, round(ewma, 2))

    # 1. Same-commit flips (strongest flaky signal)
    commit_outcomes: dict[str, set[str]] = {}
    for p in decisive:
        bucket = "pass" if p.status in PASS_STATUSES else "fail"
        commit_outcomes.setdefault(p.commit_sha, set()).add(bucket)
    same_commit_flips = sum(1 for outcomes in commit_outcomes.values() if len(outcomes) == 2)

    # 2. Sequential transitions P <-> F
    transitions = 0
    prev_pass = decisive[0].status in PASS_STATUSES
    for p in decisive[1:]:
        curr_pass = p.status in PASS_STATUSES
        if curr_pass != prev_pass:
            transitions += 1
            prev_pass = curr_pass

    total_pairs = max(len(decisive) - 1, 1)
    flip_rate = transitions / total_pairs
    w_lb = wilson_lower_bound(transitions, total_pairs)

    # Guard: brand-new tests (< 3 decisive runs) without same-commit flip stay stable
    if len(decisive) < 3 and same_commit_flips == 0:
        return FlakyMetrics(0.0, "stable", 0, flip_rate, w_lb, round(ewma, 2))

    # Guard: single transition (e.g., 20 passes then 5 consecutive fails = real regression)
    if transitions <= 1 and same_commit_flips == 0:
        return FlakyMetrics(0.0, "stable", 0, flip_rate, w_lb, round(ewma, 2))

    score = 0.0
    if same_commit_flips > 0:
        score += min(0.75, 0.65 + 0.10 * (same_commit_flips - 1))
    score += 0.65 * w_lb + 0.35 * flip_rate
    flaky_score = round(min(1.0, max(0.0, score)), 4)

    return FlakyMetrics(
        flaky_score=flaky_score,
        classification=classify_flaky_score(flaky_score),
        same_commit_flips=same_commit_flips,
        flip_rate=round(flip_rate, 4),
        wilson_lower_bound=round(w_lb, 4),
        avg_duration_ms=round(ewma, 2),
    )


async def analyze_test_run(db: AsyncSession, test_run_id: uuid.UUID) -> TestRun:
    """Cluster failures and recompute flaky scores for all test cases in a TestRun."""
    run = await db.get(TestRun, test_run_id)
    if run is None:
        raise ValueError(f"TestRun {test_run_id} not found")

    results_stmt = select(TestResult).where(TestResult.test_run_id == run.id)
    run_results = list((await db.execute(results_stmt)).scalars().all())

    touched_case_ids: set[uuid.UUID] = set()
    for res in run_results:
        touched_case_ids.add(res.test_case_id)
        if res.status in FAIL_STATUSES and res.error_cluster_id is None:
            cluster = await cluster_error(
                db=db,
                repo_id=run.repo_id,
                error_message=res.error_message,
                stacktrace=res.stacktrace,
            )
            res.error_cluster_id = cluster.id

    cutoff = utc_now() - timedelta(days=30)
    flaky_in_run = 0

    for case_id in touched_case_ids:
        tc = await db.get(TestCase, case_id)
        if tc is None:
            continue

        hist_stmt = (
            select(TestResult.status, TestResult.duration_ms, TestRun.commit_sha)
            .join(TestRun, TestResult.test_run_id == TestRun.id)
            .where(TestResult.test_case_id == case_id, TestResult.created_at >= cutoff)
            .order_by(TestResult.created_at.asc())
            .limit(50)
        )
        rows = (await db.execute(hist_stmt)).all()
        points = [
            HistoryPoint(commit_sha=row.commit_sha, status=row.status, duration_ms=row.duration_ms)
            for row in rows
        ]
        metrics = compute_flaky_metrics(points)
        tc.flaky_score = metrics.flaky_score
        tc.avg_duration_ms = metrics.avg_duration_ms
        if metrics.flaky_score >= 0.30:
            flaky_in_run += 1

    run.flaky_tests = flaky_in_run
    run.status = "processed"
    await db.commit()
    await db.refresh(run)
    return run
