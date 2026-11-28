import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
async def test_health() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get(
            "/health", headers={"X-Correlation-Id": "test-request"}
        )
        assert response.json() == {"status": "ok"}
        assert response.headers["X-Correlation-Id"] == "test-request"
