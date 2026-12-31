import uuid
from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import QuarantineRule, TestCase, utc_now

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


async def test_quarantine_crud_ttl_and_sync(
    db_session: AsyncSession,
    api_client: AsyncClient,
) -> None:
    created = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/quarantine"},
    )
    assert created.status_code == 201
    repo_id = created.json()["repo"]["id"]
    repo_uuid = uuid.UUID(repo_id)
    api_key = created.json()["plaintext_key"]

    tc_active = TestCase(
        repo_id=repo_uuid,
        test_uid="tests/test_a.py::test_flaky_one",
        flaky_score=0.85,
    )
    tc_expired = TestCase(
        repo_id=repo_uuid,
        test_uid="tests/test_b.py::test_old_expired",
        flaky_score=0.50,
    )
    db_session.add_all([tc_active, tc_expired])
    await db_session.flush()

    # Insert an already-expired rule directly
    db_session.add(
        QuarantineRule(
            repo_id=tc_expired.repo_id,
            test_case_id=tc_expired.id,
            status="active",
            action="skip",
            reason="manual",
            expires_at=utc_now() - timedelta(days=1),
        )
    )
    await db_session.commit()

    # Create active rule via API
    q_create = await api_client.post(
        f"/api/v1/repos/{repo_id}/quarantine",
        headers=ADMIN_HEADERS,
        json={
            "test_case_id": str(tc_active.id),
            "action": "xfail",
            "reason": "auto_flaky",
            "ttl_days": 14,
        },
    )
    assert q_create.status_code == 201
    rule_id = q_create.json()["id"]

    # Sync endpoint returns ONLY non-expired active rule
    sync_res = await api_client.get(
        "/api/v1/quarantine",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert sync_res.status_code == 200
    rules = sync_res.json()["rules"]
    assert len(rules) == 1
    assert rules[0]["test_uid"] == "tests/test_a.py::test_flaky_one"
    assert rules[0]["action"] == "xfail"

    # Resolve rule -> sync returns empty list
    del_res = await api_client.delete(
        f"/api/v1/repos/{repo_id}/quarantine/{rule_id}",
        headers=ADMIN_HEADERS,
    )
    assert del_res.status_code == 204

    sync_after = await api_client.get(
        "/api/v1/quarantine",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert sync_after.json()["rules"] == []
