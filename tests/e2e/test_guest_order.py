"""Fixed table QR opens a guest session without PIN and requires approval."""

import os
import asyncio
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()
pytestmark = pytest.mark.asyncio


async def test_guest_order_without_pin_and_staff_decision() -> None:
    suffix = uuid4().hex[:10]
    async with httpx.AsyncClient(
        base_url=os.getenv("GATEWAY_URL", "http://127.0.0.1").rstrip("/") + "/api/",
        timeout=15,
    ) as client:
        admin_login = await client.post(
            "auth/login",
            json={
                "username": os.environ["ADMIN_USERNAME"],
                "password": os.environ["ADMIN_PASSWORD"],
            },
        )
        admin_login.raise_for_status()
        admin = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
        staff_name = "guest-waiter-" + suffix
        staff_pass = uuid4().hex
        response = await client.post(
            "users",
            headers=admin,
            json={
                "username": staff_name,
                "password": staff_pass,
                "full_name": staff_name,
                "role": "waiter",
            },
        )
        response.raise_for_status()
        waiter_login = await client.post(
            "auth/login", json={"username": staff_name, "password": staff_pass}
        )
        waiter_login.raise_for_status()
        waiter = {"Authorization": "Bearer " + waiter_login.json()["access_token"]}
        barista_name = "guest-barista-" + suffix
        barista_pass = uuid4().hex
        barista_user = await client.post(
            "users",
            headers=admin,
            json={
                "username": barista_name,
                "password": barista_pass,
                "full_name": barista_name,
                "role": "barista",
            },
        )
        barista_user.raise_for_status()
        barista_login = await client.post(
            "auth/login", json={"username": barista_name, "password": barista_pass}
        )
        barista_login.raise_for_status()
        barista = {"Authorization": "Bearer " + barista_login.json()["access_token"]}
        table = await client.post(
            "tables",
            headers=admin,
            json={"name": "QR " + suffix, "zone": "test"},
        )
        table.raise_for_status()
        table_id = table.json()["id"]
        category = await client.post(
            "menu/categories", headers=admin, json={"name": "QR " + suffix}
        )
        category.raise_for_status()
        product = await client.post(
            "menu/products",
            headers=admin,
            json={
                "name": "QR coffee " + suffix,
                "category_id": category.json()["id"],
                "base_price": 29000,
            },
        )
        product.raise_for_status()
        ingredient = await client.post(
            "inventory/ingredients",
            headers=admin,
            json={
                "name": "QR stock " + suffix,
                "unit": "g",
                "stock_quantity": 100,
                "min_stock": 0,
            },
        )
        ingredient.raise_for_status()
        recipe = await client.put(
            "inventory/recipes/" + product.json()["id"],
            headers=admin,
            json={
                "ingredients": [
                    {"ingredient_id": ingredient.json()["id"], "quantity": 10}
                ]
            },
        )
        recipe.raise_for_status()
        guest_path = f"table-sessions/{table_id}/guest"
        public = await client.get(f"table-sessions/{table_id}/public")
        public.raise_for_status()
        assert not public.json()["is_open"]
        guest = await client.post(guest_path)
        guest.raise_for_status()
        public = await client.get(f"table-sessions/{table_id}/public")
        public.raise_for_status()
        assert public.json()["is_open"]
        token = {"X-Guest-Token": guest.json()["guest_token"]}
        request_key = uuid4().hex
        order_body = {
            "table_id": table_id,
            "items": [{"product_id": product.json()["id"], "quantity": 1}],
        }

        async def submit(guest_token: dict[str, str], key: str) -> httpx.Response:
            for _ in range(5):
                try:
                    response = await client.post(
                        "guest/orders",
                        headers={**guest_token, "Idempotency-Key": key},
                        json=order_body,
                        timeout=30,
                    )
                except httpx.TimeoutException:
                    await asyncio.sleep(1)
                    continue
                if response.status_code != 503:
                    return response
                await asyncio.sleep(1)
            raise AssertionError("Guest order was unavailable after retries")

        first = await submit(token, request_key)
        first.raise_for_status()
        assert first.json()["status"] == "AWAITING_APPROVAL"
        again = await submit(token, request_key)
        assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
        changed = await client.patch(
            f"guest/orders/{first.json()['id']}/items/{first.json()['items'][0]['id']}",
            headers=token,
            json={"quantity": 2},
        )
        changed.raise_for_status()
        assert changed.json()["items"][0]["quantity"] == 2
        assert Decimal(changed.json()["subtotal"]) == 58000
        assert (
            await client.post(f"table-sessions/{table_id}/close", headers=waiter)
        ).status_code == 409
        decision = await client.post(
            f"orders/{first.json()['id']}/decision",
            headers=waiter,
            json={"accept": False},
        )
        decision.raise_for_status()
        assert decision.json()["status"] == "REJECTED"
        closed = await client.post(f"table-sessions/{table_id}/close", headers=waiter)
        closed.raise_for_status()
        assert closed.json()["status"] == "CLOSED"
        assert (
            await client.get(f"guest/orders/{first.json()['id']}", headers=token)
        ).status_code == 401
        guest_again = await client.post(guest_path)
        guest_again.raise_for_status()
        second = await submit(
            {"X-Guest-Token": guest_again.json()["guest_token"]}, uuid4().hex
        )
        second.raise_for_status()
        accepted = await client.post(
            f"orders/{second.json()['id']}/decision",
            headers=waiter,
            json={"accept": True},
        )
        accepted.raise_for_status()
        assert accepted.json()["status"] == "PENDING"
        for _ in range(40):
            status = await client.get(f"orders/{second.json()['id']}", headers=waiter)
            status.raise_for_status()
            if status.json()["status"] != "PENDING":
                break
            await asyncio.sleep(0.5)
        assert status.json()["status"] == "CONFIRMED"
        cancelled = await client.post(
            f"orders/{second.json()['id']}/cancel", headers=admin
        )
        cancelled.raise_for_status()
        assert cancelled.json()["status"] == "CANCELLED"
        final_close = await client.post(
            f"table-sessions/{table_id}/close", headers=waiter
        )
        final_close.raise_for_status()
        third_guest = await client.post(guest_path)
        third_guest.raise_for_status()
        third = await submit(
            {"X-Guest-Token": third_guest.json()["guest_token"]}, uuid4().hex
        )
        third.raise_for_status()
        third_id = third.json()["id"]
        approve = await client.post(
            f"orders/{third_id}/decision", headers=waiter, json={"accept": True}
        )
        approve.raise_for_status()
        for _ in range(40):
            current = await client.get(f"orders/{third_id}", headers=waiter)
            current.raise_for_status()
            if current.json()["status"] != "PENDING":
                break
            await asyncio.sleep(0.5)
        assert current.json()["status"] == "CONFIRMED"
        for headers, state in (
            (barista, "PREPARING"),
            (barista, "READY"),
            (waiter, "SERVED"),
        ):
            changed = await client.patch(
                f"orders/{third_id}/status",
                headers=headers,
                json={"status": state},
            )
            changed.raise_for_status()
        checkout = await client.post(
            f"table-sessions/{table_id}/checkout", headers=waiter
        )
        checkout.raise_for_status()
        payment = None
        payment_key = uuid4().hex
        for _ in range(40):
            payment = await client.post(
                "payments",
                headers={**admin, "Idempotency-Key": payment_key},
                json={"order_id": third_id, "method": "cash"},
            )
            if payment.status_code == 200:
                break
            assert payment.status_code == 409
            await asyncio.sleep(0.5)
        payment.raise_for_status()
        assert payment.json()["status"] == "completed"
        for _ in range(40):
            current = await client.get(f"orders/{third_id}", headers=waiter)
            current.raise_for_status()
            if current.json()["status"] == "PAID":
                break
            await asyncio.sleep(0.5)
        assert current.json()["status"] == "PAID"
        next_guest = await client.post(guest_path)
        next_guest.raise_for_status()
        assert (
            next_guest.json()["table_session_id"]
            != third_guest.json()["table_session_id"]
        )
        paid_close = await client.post(
            f"table-sessions/{table_id}/close", headers=waiter
        )
        paid_close.raise_for_status()
        fourth_guest = await client.post(guest_path)
        fourth_guest.raise_for_status()
        fourth_token = {"X-Guest-Token": fourth_guest.json()["guest_token"]}
        fourth = await submit(fourth_token, uuid4().hex)
        fourth.raise_for_status()
        cancelled_by_guest = await client.post(
            f"guest/orders/{fourth.json()['id']}/cancel", headers=fourth_token
        )
        cancelled_by_guest.raise_for_status()
        assert cancelled_by_guest.json()["status"] == "CANCELLED"
        (
            await client.post(f"table-sessions/{table_id}/close", headers=waiter)
        ).raise_for_status()
        assert (await client.post("auth/logout", headers=waiter)).status_code == 204
        assert (await client.get("auth/me", headers=waiter)).status_code == 401
