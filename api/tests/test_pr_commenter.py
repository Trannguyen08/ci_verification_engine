import json

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.db.models import Repository, TestCase, TestResult, TestRun
from verigate_api.services.github_client import GitHubClient
from verigate_api.services.pr_summary import (
    PR_COMMENT_MARKER,
    build_pr_comment_markdown,
)
from verigate_api.workers.analyze_run import process_test_run_job


async def test_pr_comment_markdown_and_upsert(db_session: AsyncSession) -> None:
    repo = Repository(full_name="acme/demo", default_branch="main")
    db_session.add(repo)
    await db_session.flush()

    # Baseline green run on main (10s)
    baseline = TestRun(
        repo_id=repo.id,
        commit_sha="base111",
        branch="main",
        provider="github_actions",
        external_run_id="base-1",
        job_name="unit",
        total_tests=1,
        failed_tests=0,
        duration_ms=10000,
    )
    db_session.add(baseline)

    # PR run (12s -> +20%) with 12 failures (tests >10 collapse) + 1 quarantined
    pr_run = TestRun(
        repo_id=repo.id,
        commit_sha="pr9999999",
        branch="feat/x",
        pr_number=42,
        provider="github_actions",
        external_run_id="pr-1",
        job_name="unit",
        total_tests=13,
        failed_tests=12,
        quarantined_tests=1,
        duration_ms=12000,
    )
    db_session.add(pr_run)
    await db_session.flush()

    for i in range(12):
        tc = TestCase(repo_id=repo.id, test_uid=f"tests/test_{i}.py::test_fail_{i}")
        db_session.add(tc)
        await db_session.flush()
        db_session.add(
            TestResult(
                test_run_id=pr_run.id,
                test_case_id=tc.id,
                status="failed",
                duration_ms=250,
                error_message=f"AssertionError: bug {i}",
            )
        )

    tc_q = TestCase(repo_id=repo.id, test_uid="tests/test_q.py::test_flaky", flaky_score=0.82)
    db_session.add(tc_q)
    await db_session.flush()
    db_session.add(
        TestResult(
            test_run_id=pr_run.id,
            test_case_id=tc_q.id,
            status="xfailed",
            duration_ms=100,
            was_quarantined=True,
        )
    )
    await db_session.commit()

    md = await build_pr_comment_markdown(db_session, pr_run.id)
    assert PR_COMMENT_MARKER in md
    assert "+20.0%" in md
    assert "Show 2 more failed tests" in md
    assert "**Quarantined**" in md

    # Test GitHubClient upsert: first POST (creates), second PATCH (updates existing sticky comment)
    stored_comments: list[dict] = []
    methods_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods_called.append(f"{request.method} {request.url.path}")
        if request.method == "GET":
            return httpx.Response(200, json=stored_comments)
        if request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            comment = {"id": 777, "body": payload["body"]}
            stored_comments.append(comment)
            return httpx.Response(201, json=comment)
        if request.method == "PATCH":
            payload = json.loads(request.content.decode("utf-8"))
            stored_comments[0]["body"] = payload["body"]
            return httpx.Response(200, json=stored_comments[0])
        return httpx.Response(404)

    gh = GitHubClient(token="ghp_test", transport=httpx.MockTransport(handler))
    await process_test_run_job(db_session, pr_run.id, github_client=gh)
    await process_test_run_job(db_session, pr_run.id, github_client=gh)

    assert "POST /repos/acme/demo/issues/42/comments" in methods_called
    assert "PATCH /repos/acme/demo/issues/comments/777" in methods_called
    assert len(stored_comments) == 1
