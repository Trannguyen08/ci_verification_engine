"""PR verification summary Markdown formatter and latency delta calculator (P0.6)."""

import statistics
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from verigate_api.db.models import Repository, TestResult, TestRun

PR_COMMENT_MARKER = "<!-- verigate-pr-summary -->"
MAX_INLINE_FAILURES = 10


def _format_duration(ms: int | float) -> str:
    seconds = ms / 1000.0
    if seconds < 60:
        return f"{seconds:.2f}s"
    minutes, rem = divmod(seconds, 60)
    return f"{int(minutes)}m {rem:.1f}s"


def _format_delta(current_ms: int, baseline_ms: float | None) -> str:
    if baseline_ms is None or baseline_ms <= 0:
        return "—"
    diff_ms = current_ms - baseline_ms
    pct = (diff_ms / baseline_ms) * 100.0
    sign = "+" if diff_ms >= 0 else "-"
    return f"{sign}{_format_duration(abs(diff_ms))} ({sign}{abs(pct):.1f}%)"


async def compute_baseline_duration_ms(
    db: AsyncSession,
    repo: Repository,
    job_name: str,
    exclude_run_id: uuid.UUID,
) -> float | None:
    """Median duration of the last 10 green runs on default_branch for the same job."""
    stmt = (
        select(TestRun.duration_ms)
        .where(
            TestRun.repo_id == repo.id,
            TestRun.branch == repo.default_branch,
            TestRun.job_name == job_name,
            TestRun.failed_tests == 0,
            TestRun.id != exclude_run_id,
            TestRun.duration_ms > 0,
        )
        .order_by(TestRun.created_at.desc())
        .limit(10)
    )
    durations = list((await db.execute(stmt)).scalars().all())
    if not durations:
        return None
    return float(statistics.median(durations))


def render_pr_summary_markdown(
    run: TestRun,
    default_branch: str,
    results: list[TestResult],
    baseline_duration_ms: float | None,
) -> str:
    """Render sticky PR summary comment Markdown."""
    passed_count = sum(1 for r in results if r.status == "passed")
    quarantined_items = [r for r in results if r.was_quarantined]
    real_failures = [
        r
        for r in results
        if r.status in ("failed", "error")
        and not r.was_quarantined
        and (r.test_case is None or r.test_case.flaky_score < 0.70)
    ]
    flaky_items = [
        r
        for r in results
        if not r.was_quarantined and r.test_case is not None and r.test_case.flaky_score >= 0.30
    ]

    delta_str = _format_delta(run.duration_ms, baseline_duration_ms)
    lines = [
        PR_COMMENT_MARKER,
        "## VeriGate Verification Summary",
        "",
        f"| Metric | Count / Value | Delta vs `{default_branch}` |",
        "| :--- | :---: | :---: |",
        f"| Passed | {passed_count} | — |",
        f"| Failed (Action Required) | {len(real_failures)} | — |",
        f"| Suspected / Known Flaky | {len(flaky_items)} | — |",
        f"| Quarantined (Soft-failed) | {len(quarantined_items)} | — |",
        f"| Total Duration | {_format_duration(run.duration_ms)} | {delta_str} |",
    ]

    if real_failures:
        lines.extend(["", "### Failed Tests (Action Required)"])
        visible = real_failures[:MAX_INLINE_FAILURES]
        overflow = real_failures[MAX_INLINE_FAILURES:]
        for item in visible:
            uid = item.test_case.test_uid if item.test_case else str(item.test_case_id)
            score = item.test_case.flaky_score if item.test_case else 0.0
            lines.append(
                f"- `{uid}` (`{_format_duration(item.duration_ms)}`) — Flaky Score: `{score:.2f}`"
            )
            if item.error_message:
                first_line = item.error_message.splitlines()[0][:180]
                lines.append(f"  - Error: `{first_line}`")
        if overflow:
            lines.append("")
            lines.append(f"<details><summary>Show {len(overflow)} more failed tests</summary>")
            lines.append("")
            for item in overflow:
                uid = item.test_case.test_uid if item.test_case else str(item.test_case_id)
                lines.append(f"- `{uid}` (`{_format_duration(item.duration_ms)}`)")
            lines.append("")
            lines.append("</details>")

    if quarantined_items or flaky_items:
        lines.extend(["", "### Flaky & Quarantined Tests"])
        seen_uids: set[str] = set()
        for item in [*quarantined_items, *flaky_items]:
            uid = item.test_case.test_uid if item.test_case else str(item.test_case_id)
            if uid in seen_uids:
                continue
            seen_uids.add(uid)
            score = item.test_case.flaky_score if item.test_case else 0.0
            tag = "**Quarantined**" if item.was_quarantined else "Flaky"
            lines.append(f"- `{uid}` — {tag} | Flaky Score: `{score:.2f}`")

    short_sha = run.commit_sha[:7]
    lines.extend(
        [
            "",
            f"<sub>Commit: `{short_sha}` • Job: `{run.job_name}` • Powered by VeriGate</sub>",
        ]
    )
    return "\n".join(lines)


async def build_pr_comment_markdown(db: AsyncSession, test_run_id: uuid.UUID) -> str:
    run = await db.get(TestRun, test_run_id)
    if run is None:
        raise ValueError(f"TestRun {test_run_id} not found")
    repo = await db.get(Repository, run.repo_id)
    if repo is None:
        raise ValueError(f"Repository {run.repo_id} not found")

    stmt = (
        select(TestResult)
        .options(selectinload(TestResult.test_case))
        .where(TestResult.test_run_id == run.id)
    )
    results = list((await db.execute(stmt)).scalars().all())
    baseline_ms = await compute_baseline_duration_ms(db, repo, run.job_name, run.id)
    return render_pr_summary_markdown(run, repo.default_branch, results, baseline_ms)
