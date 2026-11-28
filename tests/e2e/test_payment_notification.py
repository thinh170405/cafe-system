import asyncio
import json
import os
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from dotenv import load_dotenv
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import InvalidStatus

load_dotenv()
GATEWAY = os.getenv("GATEWAY_URL", "http://127.0.0.1").rstrip("/")
WS_URL = GATEWAY.replace("http", "ws", 1) + "/api/notifications/ws"
pytestmark = pytest.mark.asyncio


async def notice(socket: ClientConnection, event_type: str, order_id: str) -> dict:
    async with asyncio.timeout(20):
        while True:
            item = json.loads(await socket.recv())
            if (
                item["event_type"] == event_type
                and item["payload"].get("order_id") == order_id
            ):
                return item


async def test_payment_and_notifications() -> None:
    suffix = uuid4().hex[:12]
    async with httpx.AsyncClient(base_url=GATEWAY + "/api/", timeout=10) as client:

        async def login(name: str, password: str) -> str:
            response = await client.post(
                "auth/login", json={"username": name, "password": password}
            )
            return response.raise_for_status().json()["access_token"]

        tokens = {
            "admin": await login(
                os.environ["ADMIN_USERNAME"], os.environ["ADMIN_PASSWORD"]
            )
        }

        async def request(
            method: str,
            path: str,
            role: str = "admin",
            key: str | None = None,
            **kwargs: object,
        ) -> httpx.Response:
            headers = {"Authorization": "Bearer " + tokens[role]} if role else {}
            if key is not None:
                headers["Idempotency-Key"] = key
            return await client.request(method, path, headers=headers, **kwargs)

        for role in ("cashier", "barista", "waiter"):
            name = f"pay-{role}-{suffix}"
            password = uuid4().hex
            (
                await request(
                    "POST",
                    "users",
                    json={
                        "username": name,
                        "full_name": name,
                        "password": password,
                        "role": role,
                    },
                )
            ).raise_for_status()
            tokens[role] = await login(name, password)
        assert (
            await request("GET", "notifications/recent?channel=admin", "cashier")
        ).status_code == 403
        assert (
            await request("GET", "notifications/recent?channel=floor", "")
        ).status_code == 401
        with pytest.raises(InvalidStatus):
            async with connect(f"{WS_URL}?channel=bar&token={tokens['cashier']}"):
                pytest.fail("Cashier subscribed to bar")

        table = (
            (
                await request(
                    "POST", "tables", json={"name": "Payment " + suffix, "zone": "test"}
                )
            )
            .raise_for_status()
            .json()
        )
        category = (
            (
                await request(
                    "POST", "menu/categories", json={"name": "Payment " + suffix}
                )
            )
            .raise_for_status()
            .json()
        )
        product = (
            (
                await request(
                    "POST",
                    "menu/products",
                    json={
                        "name": "Demo coffee",
                        "category_id": category["id"],
                        "base_price": 23000,
                    },
                )
            )
            .raise_for_status()
            .json()
        )
        ingredient = (
            (
                await request(
                    "POST",
                    "inventory/ingredients",
                    json={
                        "name": "Payment " + suffix,
                        "unit": "g",
                        "stock_quantity": 100,
                        "min_stock": 0,
                    },
                )
            )
            .raise_for_status()
            .json()
        )
        recipe = "inventory/recipes/" + product["id"]
        (
            await request(
                "PUT",
                recipe,
                json={
                    "ingredients": [{"ingredient_id": ingredient["id"], "quantity": 10}]
                },
            )
        ).raise_for_status()

        async def make_served(bar: ClientConnection, floor: ClientConnection) -> str:
            order = (
                (
                    await request(
                        "POST",
                        "orders",
                        "waiter",
                        json={
                            "table_id": table["id"],
                            "items": [{"product_id": product["id"], "quantity": 1}],
                        },
                    )
                )
                .raise_for_status()
                .json()
            )
            key = order["id"]
            await notice(bar, "order.confirmed", key)
            early = await request(
                "POST",
                "payments",
                "cashier",
                uuid4().hex,
                json={"order_id": key, "method": "cash"},
            )
            assert early.status_code == 409
            for role, status in (
                ("barista", "PREPARING"),
                ("barista", "READY"),
                ("waiter", "SERVED"),
            ):
                (
                    await request(
                        "PATCH", f"orders/{key}/status", role, json={"status": status}
                    )
                ).raise_for_status()
            await notice(floor, "order.ready", key)
            return key

        async def take(order_id: str, method: str, key: str) -> httpx.Response:
            for _ in range(60):
                response = await request(
                    "POST",
                    "payments",
                    "cashier",
                    key,
                    json={"order_id": order_id, "method": method},
                )
                if (
                    response.status_code != 409
                    or response.json()["error"]["code"] != "ORDER_NOT_PAYABLE"
                ):
                    return response
                await asyncio.sleep(0.1)
            return response

        async def paid(order_id: str, floor: ClientConnection) -> None:
            live = await notice(floor, "payment.completed", order_id)
            history = (
                (await request("GET", "notifications/recent?channel=floor", "cashier"))
                .raise_for_status()
                .json()
            )
            assert [item["event_id"] for item in history].count(live["event_id"]) == 1
            for _ in range(60):
                if (
                    await request("GET", f"orders/{order_id}")
                ).raise_for_status().json()["status"] == "PAID":
                    break
                await asyncio.sleep(0.1)
            else:
                pytest.fail("Order did not become PAID")
            invoice = (
                (await request("GET", f"invoices/{order_id}", "cashier"))
                .raise_for_status()
                .json()
            )
            assert Decimal(invoice["total"]) == Decimal(23000)
            assert invoice["items_json"][0]["product_name"] == "Demo coffee"

        async def table_status() -> str:
            rows = (await request("GET", "tables")).raise_for_status().json()
            return next(row["status"] for row in rows if row["id"] == table["id"])

        try:
            async with (
                connect(f"{WS_URL}?token={tokens['barista']}&channel=bar") as bar,
                connect(f"{WS_URL}?token={tokens['cashier']}&channel=floor") as floor,
            ):
                cash_order = await make_served(bar, floor)
                qr_order = await make_served(bar, floor)
                key = uuid4().hex
                payments = await asyncio.gather(
                    *(take(cash_order, "cash", key) for _ in range(3))
                )
                ids = {
                    response.raise_for_status().json()["id"] for response in payments
                }
                assert len(ids) == 1
                assert (
                    await request(
                        "POST",
                        "payments",
                        "cashier",
                        key,
                        json={"order_id": cash_order, "method": "qr"},
                    )
                ).status_code == 409
                await paid(cash_order, floor)
                assert await table_status() == "occupied"
                body = {"order_id": qr_order, "method": "qr"}
                assert (
                    await request("POST", "payments", "waiter", uuid4().hex, json=body)
                ).status_code == 403
                assert (
                    await request("POST", "payments", "cashier", json=body)
                ).status_code == 422
                attempts = await asyncio.gather(
                    take(qr_order, "qr", uuid4().hex), take(qr_order, "qr", uuid4().hex)
                )
                assert sorted(r.status_code for r in attempts) == [200, 409]
                pending = next(r.json() for r in attempts if r.is_success)
                assert pending["status"] == "pending"
                assert (await request("GET", f"invoices/{qr_order}")).status_code == 404
                callback = f"payments/{pending['id']}/qr-callback"
                assert (
                    await client.post(callback, json={"status": "failed"})
                ).raise_for_status().json()["status"] == "failed"
                assert (
                    await client.post(callback, json={"status": "completed"})
                ).raise_for_status().json()["status"] == "failed"
                assert (await request("GET", f"orders/{qr_order}")).json()[
                    "status"
                ] == "SERVED"
                retry = (
                    (await take(qr_order, "qr", uuid4().hex)).raise_for_status().json()
                )
                callback = f"payments/{retry['id']}/qr-callback"
                responses = await asyncio.gather(
                    *(
                        client.post(callback, json={"status": "completed"})
                        for _ in range(2)
                    )
                )
                assert all(
                    r.raise_for_status().json()["status"] == "completed"
                    for r in responses
                )
                await paid(qr_order, floor)
                assert await table_status() == "free"
        finally:
            await request("PUT", recipe, json={"ingredients": []})
            await request("DELETE", "menu/products/" + product["id"])
            await request("DELETE", "menu/categories/" + category["id"])
