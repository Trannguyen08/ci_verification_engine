from httpx import AsyncClient


async def test_liveness_endpoint(api_client: AsyncClient) -> None:
    response = await api_client.get("/health/live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "verigate-api"


async def test_health_endpoint(api_client: AsyncClient) -> None:
    response = await api_client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "verigate-api"
    assert payload["checks"]["database"] == "ok"
