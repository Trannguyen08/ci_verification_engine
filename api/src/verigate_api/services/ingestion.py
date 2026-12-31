"""Idempotent test report ingestion service (P0.2)."""

import gzip

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.core.redis import enqueue_analysis_job
from verigate_api.db.models import Repository, TestCase, TestResult, TestRun, utc_now
from verigate_api.schemas.ingest import IngestMetadata, IngestResponse
from verigate_api.services.parsers import parse_report


class PayloadTooLargeError(Exception):
    """Raised when uploaded or decompressed report exceeds configured limit."""


def _maybe_decompress(raw_bytes: bytes) -> bytes:
    if len(raw_bytes) > settings.max_ingest_bytes:
        raise PayloadTooLargeError("Report payload exceeds maximum allowed size")
    if raw_bytes[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(raw_bytes)
        except Exception as exc:
            raise ValueError(f"Invalid gzip payload: {exc}") from exc
        if len(data) > settings.max_ingest_bytes:
            raise PayloadTooLargeError("Decompressed report exceeds maximum allowed size")
        return data
    return raw_bytes


def _truncate_text(text: str | None, max_bytes: int) -> str | None:
    if text is None:
        return None
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore") + "\n...[truncated]"


async def ingest_report(
    db: AsyncSession,
    repo: Repository,
    metadata: IngestMetadata,
    raw_bytes: bytes,
    redis_client: Redis | None = None,
) -> IngestResponse:
    content = _maybe_decompress(raw_bytes)
    parsed = parse_report(metadata.report_format, content)

    stmt = select(TestRun).where(
        TestRun.repo_id == repo.id,
        TestRun.provider == metadata.provider,
        TestRun.external_run_id == metadata.external_run_id,
        TestRun.job_name == metadata.job_name,
    )
    existing_run = (await db.execute(stmt)).scalar_one_or_none()

    if metadata.report_format == "coverage_xml":
        cov_dict = parsed.coverage.model_dump() if parsed.coverage else None
        if existing_run is not None:
            existing_run.coverage_summary = cov_dict
            await db.commit()
            return IngestResponse(
                test_run_id=existing_run.id,
                status="accepted",
                parsed_tests=existing_run.total_tests,
                failed_tests=existing_run.failed_tests,
                idempotent_replay=False,
                coverage_summary=parsed.coverage,
            )

        run = TestRun(
            repo_id=repo.id,
            commit_sha=metadata.commit_sha,
            branch=metadata.branch,
            pr_number=metadata.pr_number,
            provider=metadata.provider,
            external_run_id=metadata.external_run_id,
            job_name=metadata.job_name,
            status="pending",
            coverage_summary=cov_dict,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return IngestResponse(
            test_run_id=run.id,
            status="accepted",
            parsed_tests=0,
            failed_tests=0,
            idempotent_replay=False,
            coverage_summary=parsed.coverage,
        )

    if existing_run is not None and existing_run.total_tests > 0:
        return IngestResponse(
            test_run_id=existing_run.id,
            status="accepted",
            parsed_tests=existing_run.total_tests,
            failed_tests=existing_run.failed_tests,
            idempotent_replay=True,
        )

    failed_count = sum(1 for r in parsed.results if r.status in ("failed", "error"))
    quarantined_count = sum(1 for r in parsed.results if r.was_quarantined)

    if existing_run is not None:
        run = existing_run
        run.total_tests = len(parsed.results)
        run.failed_tests = failed_count
        run.quarantined_tests = quarantined_count
        run.duration_ms = parsed.total_duration_ms
    else:
        run = TestRun(
            repo_id=repo.id,
            commit_sha=metadata.commit_sha,
            branch=metadata.branch,
            pr_number=metadata.pr_number,
            provider=metadata.provider,
            external_run_id=metadata.external_run_id,
            job_name=metadata.job_name,
            status="pending",
            total_tests=len(parsed.results),
            failed_tests=failed_count,
            quarantined_tests=quarantined_count,
            duration_ms=parsed.total_duration_ms,
        )
        db.add(run)
        await db.flush()

    unique_uids = list({r.test_uid for r in parsed.results})
    existing_cases: dict[str, TestCase] = {}
    if unique_uids:
        cases_stmt = select(TestCase).where(
            TestCase.repo_id == repo.id,
            TestCase.test_uid.in_(unique_uids),
        )
        for tc in (await db.execute(cases_stmt)).scalars().all():
            existing_cases[tc.test_uid] = tc

    now = utc_now()
    for item in parsed.results:
        tc = existing_cases.get(item.test_uid)
        if tc is None:
            tc = TestCase(
                repo_id=repo.id,
                test_uid=item.test_uid,
                file_path=item.file_path,
                suite_name=item.suite_name,
                framework=metadata.framework,
                total_runs=0,
                total_failures=0,
                last_seen_at=now,
            )
            db.add(tc)
            existing_cases[item.test_uid] = tc

        tc.total_runs += 1
        if item.status in ("failed", "error"):
            tc.total_failures += 1
        tc.last_seen_at = now
        if item.file_path and not tc.file_path:
            tc.file_path = item.file_path

    await db.flush()

    for item in parsed.results:
        tc = existing_cases[item.test_uid]
        db.add(
            TestResult(
                test_run_id=run.id,
                test_case_id=tc.id,
                status=item.status,
                duration_ms=item.duration_ms,
                retry_attempt=item.retry_attempt,
                error_message=_truncate_text(item.error_message, 4096),
                stacktrace=_truncate_text(item.stacktrace, settings.max_stacktrace_bytes),
                was_quarantined=item.was_quarantined,
                created_at=now,
            )
        )

    await db.commit()
    await enqueue_analysis_job(redis_client, run.id)

    return IngestResponse(
        test_run_id=run.id,
        status="accepted",
        parsed_tests=len(parsed.results),
        failed_tests=failed_count,
        idempotent_replay=False,
    )
