import asyncio
import os
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()
GATEWAY = os.getenv("GATEWAY_URL", "http://127.0.0.1")
pytestmark = pytest.mark.asyncio


class Cafe:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.headers: dict[str, dict[str, str]] = {}

    async def login(self, role: str, username: str, password: str) -> None:
        response = await self.client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        self.headers[role] = {
            "Authorization": "Bearer "
            + response.raise_for_status().json()["access_token"]
        }

    async def request(
        self, method: str, path: str, role: str = "admin", **kwargs: object
    ) -> httpx.Response:
        return await self.client.request(
            method, f"/api{path}", headers=self.headers[role], **kwargs
        )

    async def json(self, method: str, path: str, role: str = "admin", **kwargs: object):
        response = await self.request(method, path, role, **kwargs)
        assert response.is_success, response.text
        return response.json()

    async def stock(self, key: str) -> Decimal:
        rows = await self.json("GET", "/inventory/ingredients")
        return next(Decimal(row["stock_quantity"]) for row in rows if row["id"] == key)

    async def reserved(self, key: str) -> Decimal:
        rows = await self.json("GET", "/inventory/ingredients")
        return next(
            Decimal(row["reserved_quantity"]) for row in rows if row["id"] == key
        )

    async def order_state(self, key: str, expected: str, change_id: str | None = None):
        for _ in range(60):
            order = await self.json("GET", f"/orders/{key}")
            if change_id is None:
                current = order["status"]
            else:
                current = next(
                    row["status"]
                    for row in order["item_changes"]
                    if row["id"] == change_id
                )
            if current == expected:
                return order
            await asyncio.sleep(0.25)
        pytest.fail(f"Expected {expected}, saw {current}: {order}")


async def test_stock_saga_and_compensation() -> None:
    async with httpx.AsyncClient(base_url=GATEWAY, timeout=10) as client:
        cafe = Cafe(client)
        await cafe.login(
            "admin", os.environ["ADMIN_USERNAME"], os.environ["ADMIN_PASSWORD"]
        )
        suffix = uuid4().hex[:12]
        username = f"saga-cashier-{suffix}"
        password = uuid4().hex
        await cafe.json(
            "POST",
            "/users",
            json={
                "username": username,
                "password": password,
                "full_name": "Saga test",
                "role": "cashier",
            },
        )
        await cafe.login("cashier", username, password)
        assert (
            await cafe.request("GET", "/inventory/ingredients", "cashier")
        ).status_code == 403
        assert (await client.get("/api/orders")).status_code == 401

        table = await cafe.json(
            "POST", "/tables", json={"name": "Saga " + suffix, "zone": "test"}
        )
        ingredient = await cafe.json(
            "POST",
            "/inventory/ingredients",
            json={
                "name": "Stock " + suffix,
                "unit": "g",
                "stock_quantity": 100,
                "min_stock": 70,
            },
        )
        imported = await cafe.json(
            "POST",
            f"/inventory/ingredients/{ingredient['id']}/import",
            json={"quantity": 5},
        )
        assert Decimal(imported["stock_quantity"]) == 105
        edited = await cafe.json(
            "PUT", "/inventory/ingredients", json={**ingredient, "stock_quantity": 100}
        )
        assert Decimal(edited["stock_quantity"]) == 100
        category = await cafe.json(
            "POST", "/menu/categories", json={"name": "Saga " + suffix}
        )
        product = await cafe.json(
            "POST",
            "/menu/products",
            json={
                "name": "Saga coffee",
                "category_id": category["id"],
                "base_price": 25000,
            },
        )
        await cafe.json(
            "PUT",
            f"/inventory/recipes/{product['id']}",
            json={
                "ingredients": [{"ingredient_id": ingredient["id"], "quantity": 25}],
            },
        )

        def lines(qty: int) -> dict:
            return {"items": [{"product_id": product["id"], "quantity": qty}]}

        try:
            initial = await cafe.json(
                "POST", "/orders", "cashier", json={"table_id": table["id"], **lines(1)}
            )
            key = initial["id"]
            assert initial["status"] == "PENDING"
            order = await cafe.order_state(key, "CONFIRMED")
            assert Decimal(order["subtotal"]) == 25000
            assert order["items"][0]["product_name"] == product["name"]
            assert await cafe.stock(ingredient["id"]) == 100
            assert await cafe.reserved(ingredient["id"]) == 25

            addition = await cafe.json(
                "POST", f"/orders/{key}/items", "cashier", json=lines(1)
            )
            order = await cafe.order_state(key, "ACCEPTED", addition["id"])
            assert order["status"] == "CONFIRMED"
            assert Decimal(order["subtotal"]) == 50000
            assert len(order["items"]) == 2
            assert await cafe.stock(ingredient["id"]) == 100
            assert await cafe.reserved(ingredient["id"]) == 50
            low = await cafe.json("GET", "/inventory/low-stock", "cashier")
            assert ingredient["id"] in {row["id"] for row in low}

            failed_change = await cafe.json(
                "POST", f"/orders/{key}/items", "cashier", json=lines(3)
            )
            order = await cafe.order_state(key, "REJECTED", failed_change["id"])
            assert order["status"] == "CONFIRMED"
            assert Decimal(order["subtotal"]) == 50000
            assert await cafe.stock(ingredient["id"]) == 100
            assert await cafe.reserved(ingredient["id"]) == 50

            await cafe.json("POST", f"/orders/{key}/cancel", "cashier")
            for _ in range(60):
                if await cafe.reserved(ingredient["id"]) == 0:
                    break
                await asyncio.sleep(0.25)
            assert await cafe.stock(ingredient["id"]) == 100
            assert await cafe.reserved(ingredient["id"]) == 0
            table_rows = await cafe.json("GET", "/tables")
            assert (
                next(row["status"] for row in table_rows if row["id"] == table["id"])
                == "free"
            )

            failed = await cafe.json(
                "POST", "/orders", "cashier", json={"table_id": table["id"], **lines(5)}
            )
            await cafe.order_state(failed["id"], "REJECTED")
            assert await cafe.stock(ingredient["id"]) == 100

            for role in ("barista", "waiter"):
                staff_name = f"saga-{role}-{suffix}"
                await cafe.json(
                    "POST",
                    "/users",
                    json={
                        "username": staff_name,
                        "password": password,
                        "full_name": "Saga test",
                        "role": role,
                    },
                )
                await cafe.login(role, staff_name, password)
            fresh = await cafe.json(
                "POST", "/orders", "waiter", json={"table_id": table["id"], **lines(1)}
            )
            await cafe.order_state(fresh["id"], "CONFIRMED")
            assert await cafe.stock(ingredient["id"]) == 100
            assert await cafe.reserved(ingredient["id"]) == 25
            status_path = f"/orders/{fresh['id']}/status"
            blocked = await cafe.request(
                "PATCH", status_path, "cashier", json={"status": "PREPARING"}
            )
            assert blocked.status_code == 403
            for role, status in (
                ("barista", "PREPARING"),
                ("barista", "READY"),
                ("waiter", "SERVED"),
            ):
                state = await cafe.json(
                    "PATCH", status_path, role, json={"status": status}
                )
                assert state["status"] == status
                if status == "PREPARING":
                    for _ in range(60):
                        if await cafe.reserved(ingredient["id"]) == 0:
                            break
                        await asyncio.sleep(0.25)
                    assert await cafe.stock(ingredient["id"]) == 75
        finally:
            await cafe.request(
                "PUT", f"/inventory/recipes/{product['id']}", json={"ingredients": []}
            )
            await cafe.request("DELETE", f"/menu/products/{product['id']}")
            await cafe.request("DELETE", f"/menu/categories/{category['id']}")
