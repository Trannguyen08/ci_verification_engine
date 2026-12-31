import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import ErrorCluster, Repository, TestCase, TestResult, TestRun
from verigate_api.services.clustering import cluster_error
from verigate_api.services.flaky import HistoryPoint, analyze_test_run, compute_flaky_metrics

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


def test_flaky_metrics_scenarios() -> None:
    # 1. Stable test (100% pass) -> 0.0
    stable = [HistoryPoint(f"c{i}", "passed", 100) for i in range(10)]
    assert compute_flaky_metrics(stable).flaky_score == 0.0

    # 2. Pure regression (15 passes then 5 consecutive fails) -> NOT flaky
    regression = [HistoryPoint(f"c{i}", "passed", 100) for i in range(15)] + [
        HistoryPoint(f"r{i}", "failed", 110) for i in range(5)
    ]
    reg_metrics = compute_flaky_metrics(regression)
    assert reg_metrics.flaky_score == 0.0
    assert reg_metrics.classification == "stable"

    # 3. Same-commit flip (retry pass) -> Confirmed Flaky (>= 0.70)
    retry_flaky = [
        HistoryPoint("same1", "failed", 500),
        HistoryPoint("same1", "passed", 200),
        HistoryPoint("same2", "failed", 520),
        HistoryPoint("same2", "passed", 190),
    ]
    rf_metrics = compute_flaky_metrics(retry_flaky)
    assert rf_metrics.same_commit_flips == 2
    assert rf_metrics.flaky_score >= 0.70
    assert rf_metrics.classification == "confirmed_flaky"

    # 4. Brand new test (only 2 runs, 1 pass 1 fail across different commits) -> guarded
    brand_new = [HistoryPoint("c1", "passed", 50), HistoryPoint("c2", "failed", 50)]
    assert compute_flaky_metrics(brand_new).flaky_score == 0.0


async def test_drain3_clustering_groups_dynamic_values(db_session: AsyncSession) -> None:
    repo = Repository(full_name="acme/drain")
    db_session.add(repo)
    await db_session.flush()

    c1 = await cluster_error(
        db_session,
        repo.id,
        "TimeoutError: request 550e8400-e29b-41d4-a716-446655440000 "
        "exceeded 30000ms on 10.0.0.1:8080",
        None,
    )
    c2 = await cluster_error(
        db_session,
        repo.id,
        "TimeoutError: request 123e4567-e89b-12d3-a456-426614174000 "
        "exceeded 45000ms on 10.0.0.9:9090",
        None,
    )
    await db_session.commit()

    assert c1.id == c2.id
    assert c2.occurrence_count == 2
    clusters = (
        (await db_session.execute(select(ErrorCluster).where(ErrorCluster.repo_id == repo.id)))
        .scalars()
        .all()
    )
    assert len(clusters) == 1


async def test_analyze_run_and_leaderboard_api(
    db_session: AsyncSession,
    api_client: AsyncClient,
) -> None:
    repo = Repository(full_name="acme/leaderboard")
    db_session.add(repo)
    await db_session.flush()

    tc = TestCase(repo_id=repo.id, test_uid="tests/e2e/test_pay.py::test_flaky", framework="pytest")
    db_session.add(tc)
    await db_session.flush()

    run = TestRun(
        repo_id=repo.id,
        commit_sha="deadbeef",
        branch="main",
        provider="github_actions",
        external_run_id="r-1",
        job_name="e2e",
        total_tests=2,
        failed_tests=1,
    )
    db_session.add(run)
    await db_session.flush()

    # Same-commit flip (attempt 0 failed, attempt 1 passed)
    db_session.add_all(
        [
            TestResult(
                test_run_id=run.id,
                test_case_id=tc.id,
                status="failed",
                duration_ms=400,
                retry_attempt=0,
                error_message="TimeoutError: exceeded 400ms",
            ),
            TestResult(
                test_run_id=run.id,
                test_case_id=tc.id,
                status="passed",
                duration_ms=120,
                retry_attempt=1,
            ),
        ]
    )
    await db_session.commit()

    processed = await analyze_test_run(db_session, run.id)
    assert processed.status == "processed"
    assert processed.flaky_tests == 1

    res = await api_client.get(
        f"/api/v1/repos/{repo.id}/flaky",
        headers=ADMIN_HEADERS,
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["test_uid"] == "tests/e2e/test_pay.py::test_flaky"
    assert items[0]["flaky_score"] >= 0.70
    assert items[0]["classification"] == "confirmed_flaky"
    assert uuid.UUID(items[0]["test_case_id"]) == tc.id
