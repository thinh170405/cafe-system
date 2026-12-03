"""Settle two ordering rounds with one cash transaction and one table invoice."""

import asyncio
import os
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()


@pytest.mark.asyncio
async def test_two_orders_one_table_payment() -> None:
    async with httpx.AsyncClient(
        base_url=os.getenv("GATEWAY_URL", "http://127.0.0.1").rstrip("/") + "/api",
        timeout=10,
    ) as client:

        async def login(username: str, password: str) -> dict[str, str]:
            response = await client.post(
                "/auth/login", json={"username": username, "password": password}
            )
            return {
                "Authorization": "Bearer "
                + response.raise_for_status().json()["access_token"]
            }

        admin = await login(os.environ["ADMIN_USERNAME"], os.environ["ADMIN_PASSWORD"])
        waiter = await login("waiter1", os.environ["DEMO_USER_PASSWORD"])
        barista = await login("barista1", os.environ["DEMO_USER_PASSWORD"])

        async def call(method: str, path: str, headers: dict, **kwargs):
            response = await client.request(method, path, headers=headers, **kwargs)
            assert response.is_success, response.text
            return response.json()

        product = next(
            row
            for row in await call("GET", "/menu/products", admin)
            if row["name"] == "Cà phê sữa"
        )
        suffix = uuid4().hex[:12]
        table = await call(
            "POST",
            "/tables",
            admin,
            json={"name": "Payment " + suffix, "zone": "test"},
        )
        orders = []
        for quantity in (1, 2):
            order = await call(
                "POST",
                "/orders",
                waiter,
                json={
                    "table_id": table["id"],
                    "items": [{"product_id": product["id"], "quantity": quantity}],
                },
            )
            for _ in range(80):
                order = await call("GET", "/orders/" + order["id"], waiter)
                if order["status"] == "CONFIRMED":
                    break
                await asyncio.sleep(0.25)
            assert order["status"] == "CONFIRMED"
            for status, headers in (
                ("PREPARING", barista),
                ("READY", barista),
                ("SERVED", waiter),
            ):
                order = await call(
                    "PATCH",
                    "/orders/" + order["id"] + "/status",
                    headers,
                    json={"status": status},
                )
            orders.append(order)

        bill = await call(
            "GET", "/table-payments/tables/" + table["id"] + "/bill", admin
        )
        assert len(bill["orders"]) == 2
        assert Decimal(bill["total"]) == Decimal(orders[0]["subtotal"]) + Decimal(
            orders[1]["subtotal"]
        )
        key = uuid4().hex
        payment = await call(
            "POST",
            "/table-payments",
            {**admin, "Idempotency-Key": key},
            json={"table_id": table["id"], "method": "cash"},
        )
        assert payment["status"] == "completed"
        assert Decimal(payment["amount"]) == Decimal(bill["total"])
        repeated = await call(
            "POST",
            "/table-payments",
            {**admin, "Idempotency-Key": key},
            json={"table_id": table["id"], "method": "cash"},
        )
        assert repeated["id"] == payment["id"]
        invoice = await call("GET", "/table-invoices/" + payment["id"], admin)
        assert len(invoice["orders_json"]) == 2
        assert Decimal(invoice["total"]) == Decimal(bill["total"])
        for _ in range(80):
            states = [
                (await call("GET", "/orders/" + order["id"], admin))["status"]
                for order in orders
            ]
            if states == ["PAID", "PAID"]:
                break
            await asyncio.sleep(0.25)
        assert states == ["PAID", "PAID"]
        table_state = next(
            row
            for row in await call("GET", "/tables", admin)
            if row["id"] == table["id"]
        )
        assert table_state["status"] == "free"
        assert not table_state["checkout_locked"]
