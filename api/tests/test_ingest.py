import gzip
import json
from pathlib import Path

from httpx import AsyncClient

from verigate_api.core.config import settings

FIXTURES = Path(__file__).parent / "fixtures"
ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


async def _create_repo_key(api_client: AsyncClient, full_name: str = "acme/service") -> str:
    res = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": full_name},
    )
    assert res.status_code == 201
    return str(res.json()["plaintext_key"])


async def test_ingest_junit_gzip_and_idempotency(api_client: AsyncClient) -> None:
    api_key = await _create_repo_key(api_client)
    headers = {"Authorization": f"Bearer {api_key}"}

    metadata = json.dumps(
        {
            "commit_sha": "abc1234def",
            "branch": "feat/auth",
            "pr_number": 17,
            "provider": "github_actions",
            "external_run_id": "run-999",
            "job_name": "unit-tests",
            "framework": "pytest",
            "report_format": "junit_xml",
        }
    )
    gz_payload = gzip.compress((FIXTURES / "junit.xml").read_bytes())

    first = await api_client.post(
        "/api/v1/ingest",
        headers=headers,
        data={"metadata": metadata},
        files={"file": ("junit.xml.gz", gz_payload, "application/gzip")},
    )
    assert first.status_code == 202
    first_body = first.json()
    assert first_body["parsed_tests"] == 4
    assert first_body["failed_tests"] == 1
    assert first_body["idempotent_replay"] is False

    # Replay same (provider, external_run_id, job_name) -> idempotent
    second = await api_client.post(
        "/api/v1/ingest",
        headers=headers,
        data={"metadata": metadata},
        files={"file": ("junit.xml.gz", gz_payload, "application/gzip")},
    )
    assert second.status_code == 202
    second_body = second.json()
    assert second_body["test_run_id"] == first_body["test_run_id"]
    assert second_body["idempotent_replay"] is True

    # Attach coverage XML to same run
    cov_meta = json.dumps(
        {
            "commit_sha": "abc1234def",
            "branch": "feat/auth",
            "pr_number": 17,
            "provider": "github_actions",
            "external_run_id": "run-999",
            "job_name": "unit-tests",
            "framework": "pytest",
            "report_format": "coverage_xml",
        }
    )
    cov_res = await api_client.post(
        "/api/v1/ingest",
        headers=headers,
        data={"metadata": cov_meta},
        files={
            "file": ("coverage.xml", (FIXTURES / "coverage.xml").read_bytes(), "application/xml")
        },
    )
    assert cov_res.status_code == 202
    cov_body = cov_res.json()
    assert cov_body["test_run_id"] == first_body["test_run_id"]
    assert cov_body["coverage_summary"]["lines_covered"] == 165


async def test_ingest_errors(api_client: AsyncClient) -> None:
    api_key = await _create_repo_key(api_client, "acme/errors")
    headers = {"Authorization": f"Bearer {api_key}"}

    bad_meta = await api_client.post(
        "/api/v1/ingest",
        headers=headers,
        data={"metadata": "{not-json"},
        files={"file": ("junit.xml", b"<testsuite/>", "application/xml")},
    )
    assert bad_meta.status_code == 422

    bad_xml = await api_client.post(
        "/api/v1/ingest",
        headers=headers,
        data={
            "metadata": json.dumps(
                {
                    "commit_sha": "abc1234",
                    "branch": "main",
                    "external_run_id": "run-1",
                    "report_format": "junit_xml",
                }
            )
        },
        files={"file": ("junit.xml", b"<broken", "application/xml")},
    )
    assert bad_xml.status_code == 400
