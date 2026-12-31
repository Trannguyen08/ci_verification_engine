"""Async background worker for analyzing ingested runs and posting PR comments (P0.4 & P0.6)."""

import asyncio
import json
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.core.redis import close_redis, init_redis
from verigate_api.db.models import Repository
from verigate_api.db.session import async_session_factory
from verigate_api.services.flaky import analyze_test_run
from verigate_api.services.github_client import GitHubClient
from verigate_api.services.pr_summary import build_pr_comment_markdown

logger = logging.getLogger(__name__)


async def process_test_run_job(
    db: AsyncSession,
    test_run_id: uuid.UUID,
    github_client: GitHubClient | None = None,
) -> None:
    """Analyze a TestRun (P0.4) and upsert sticky PR summary comment if enabled (P0.6)."""
    run = await analyze_test_run(db, test_run_id)
    if run.pr_number is None:
        return

    repo = await db.get(Repository, run.repo_id)
    if repo is None or not repo.settings.get("pr_comment_enabled", True):
        return

    client = github_client
    if client is None and settings.github_token:
        client = GitHubClient(token=settings.github_token)
    if client is None:
        return

    markdown = await build_pr_comment_markdown(db, run.id)
    await client.upsert_pr_comment(repo.full_name, run.pr_number, markdown)


async def run_worker_loop() -> None:
    """Blocking Redis queue consumer loop for analyze_test_run jobs."""
    redis_client = await init_redis()
    try:
        while True:
            item = await redis_client.blpop(settings.redis_analyze_queue, timeout=5)
            if not item:
                continue
            _, raw_payload = item
            try:
                payload = json.loads(raw_payload)
                run_id = uuid.UUID(payload["test_run_id"])
                async with async_session_factory() as session:
                    await process_test_run_job(session, run_id)
            except Exception:
                logger.exception("Failed to process analyze_test_run job: %s", raw_payload)
    finally:
        await close_redis()


if __name__ == "__main__":
    asyncio.run(run_worker_loop())
