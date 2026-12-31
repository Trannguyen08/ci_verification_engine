from httpx import AsyncClient

from verigate_api.core.config import settings

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


async def test_repo_crud_and_api_key_lifecycle(api_client: AsyncClient) -> None:
    # Missing/invalid admin token rejected
    unauth = await api_client.post("/api/v1/repos", json={"full_name": "acme/web"})
    assert unauth.status_code == 401

    bad_admin = await api_client.post(
        "/api/v1/repos",
        headers={"Authorization": "Bearer wrong-token"},
        json={"full_name": "acme/web"},
    )
    assert bad_admin.status_code == 401

    # Create repository + initial key
    created = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/web", "default_branch": "main"},
    )
    assert created.status_code == 201
    body = created.json()
    repo_id = body["repo"]["id"]
    key_id = body["api_key"]["id"]
    plaintext_key = body["plaintext_key"]
    assert plaintext_key.startswith("vg_live_")

    # Duplicate repo returns 409
    dup = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/web"},
    )
    assert dup.status_code == 409

    # Fetch repo
    fetched = await api_client.get(f"/api/v1/repos/{repo_id}", headers=ADMIN_HEADERS)
    assert fetched.status_code == 200
    assert fetched.json()["full_name"] == "acme/web"

    # Active API key authenticates against /api/v1/quarantine
    q_ok = await api_client.get(
        "/api/v1/quarantine",
        headers={"Authorization": f"Bearer {plaintext_key}"},
    )
    assert q_ok.status_code == 200
    assert q_ok.json()["repo"] == "acme/web"
    assert q_ok.json()["rules"] == []

    # Rotate / create second key
    second = await api_client.post(
        f"/api/v1/repos/{repo_id}/keys",
        headers=ADMIN_HEADERS,
        json={"name": "github-actions"},
    )
    assert second.status_code == 201
    second_key = second.json()["plaintext_key"]

    # Revoke first key -> first key returns 401, second key still works
    revoked = await api_client.delete(
        f"/api/v1/repos/{repo_id}/keys/{key_id}",
        headers=ADMIN_HEADERS,
    )
    assert revoked.status_code == 204

    q_revoked = await api_client.get(
        "/api/v1/quarantine",
        headers={"Authorization": f"Bearer {plaintext_key}"},
    )
    assert q_revoked.status_code == 401

    q_second = await api_client.get(
        "/api/v1/quarantine",
        headers={"Authorization": f"Bearer {second_key}"},
    )
    assert q_second.status_code == 200
