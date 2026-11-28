import os
from uuid import uuid4

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()
BASE_URL = os.getenv("GATEWAY_URL", "http://127.0.0.1")
pytestmark = pytest.mark.asyncio


async def login(
    client: httpx.AsyncClient, username: str, password: str
) -> dict[str, str]:
    response = await client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_auth() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL) as client:
        user = "test-" + uuid4().hex
        tokens = await login(
            client, os.environ["ADMIN_USERNAME"], os.environ["ADMIN_PASSWORD"]
        )
        admin = headers(tokens["access_token"])
        assert (await client.get("/api/auth/me", headers=admin)).json()[
            "role"
        ] == "admin"
        assert (await client.get("/api/auth/verify", headers=admin)).status_code == 404
        refreshed = await client.post(
            "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refreshed.status_code == 200
        assert (
            await client.get(
                "/api/auth/me", headers=headers(refreshed.json()["access_token"])
            )
        ).status_code == 200
        created = await client.post(
            "/api/users",
            headers=admin,
            json={
                "username": user,
                "full_name": "Test User",
                "password": user,
                "role": "cashier",
            },
        )
        assert created.status_code == 201, created.text
        user_id = created.json()["id"]
        cashier = headers((await login(client, user, user))["access_token"])
        assert (await client.get("/api/users", headers=cashier)).status_code == 403
        assert (
            await client.patch(
                f"/api/users/{user_id}", headers=admin, json={"is_active": False}
            )
        ).status_code == 200
        assert (await client.get("/api/auth/me", headers=cashier)).status_code == 401


async def test_menu() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL) as client:
        products = "/api/menu/products"
        categories = "/api/menu/categories"
        response = await client.get(
            products,
            headers={"X-User-Role": "admin", "X-Correlation-Id": "integration"},
        )
        assert response.status_code == 401
        assert response.json()["error"]["correlation_id"] == "integration"
        admin = headers(
            (
                await login(
                    client, os.environ["ADMIN_USERNAME"], os.environ["ADMIN_PASSWORD"]
                )
            )["access_token"]
        )
        category = await client.post(
            categories, headers=admin, json={"name": "Test-" + uuid4().hex}
        )
        assert category.status_code == 201, category.text
        category_id = category.json()["id"]
        params = {"category_id": category_id, "available": True}
        product_id = None
        try:
            assert (
                await client.get(products, headers=admin, params=params)
            ).json() == []
            created = await client.post(
                products,
                headers=admin,
                json={
                    "name": "Integration Coffee",
                    "category_id": category_id,
                    "base_price": 25000,
                    "options": [{"type": "size", "name": "Large", "extra_price": 5000}],
                },
            )
            assert created.status_code == 201, created.text
            product_id = created.json()["id"]
            listing = await client.get(products, headers=admin, params=params)
            assert listing.json()[0]["options"][0]["name"] == "Large"
            updated = await client.patch(
                f"{products}/{product_id}/availability",
                headers=admin,
                json={"is_available": False},
            )
            assert updated.status_code == 200, updated.text
            assert (
                await client.get(products, headers=admin, params=params)
            ).json() == []
        finally:
            if product_id is not None:
                await client.delete(f"{products}/{product_id}", headers=admin)
            await client.delete(f"{categories}/{category_id}", headers=admin)
