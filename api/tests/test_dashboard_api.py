import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import TestCase, TestRun

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


async def test_dashboard_list_overview_runs_and_quarantine(
    db_session: AsyncSession,
    api_client: AsyncClient,
) -> None:
    created = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/dashboard-demo"},
    )
    assert created.status_code == 201
    repo_id = created.json()["repo"]["id"]
    repo_uuid = uuid.UUID(repo_id)

    db_session.add_all(
        [
            TestRun(
                repo_id=repo_uuid,
                commit_sha="aaa1111",
                branch="main",
                provider="github_actions",
                external_run_id="dash-1",
                job_name="pytest",
                status="processed",
                total_tests=20,
                failed_tests=0,
                duration_ms=4200,
                estimated_time_saved_ms=9000,
            ),
            TestRun(
                repo_id=repo_uuid,
                commit_sha="bbb2222",
                branch="feat/ui",
                pr_number=5,
                provider="github_actions",
                external_run_id="dash-2",
                job_name="pytest",
                status="processed",
                total_tests=20,
                failed_tests=1,
                flaky_tests=1,
                duration_ms=5000,
                estimated_time_saved_ms=6000,
            ),
            TestCase(
                repo_id=repo_uuid,
                test_uid="tests/test_flaky.py::test_unstable",
                flaky_score=0.82,
            ),
        ]
    )
    await db_session.commit()

    repos_res = await api_client.get("/api/v1/repos", headers=ADMIN_HEADERS)
    assert repos_res.status_code == 200
    assert any(r["full_name"] == "acme/dashboard-demo" for r in repos_res.json())

    ov_res = await api_client.get(f"/api/v1/repos/{repo_id}/overview", headers=ADMIN_HEADERS)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["total_runs"] == 2
    assert ov["pass_rate_pct"] == 50.0
    assert ov["active_flaky_count"] == 1
    assert ov["total_time_saved_ms"] == 15000
    assert len(ov["daily_trend"]) >= 1

    runs_res = await api_client.get(f"/api/v1/repos/{repo_id}/runs", headers=ADMIN_HEADERS)
    assert runs_res.status_code == 200
    assert len(runs_res.json()) == 2

    q_res = await api_client.get(f"/api/v1/repos/{repo_id}/quarantine", headers=ADMIN_HEADERS)
    assert q_res.status_code == 200
    assert q_res.json() == []
