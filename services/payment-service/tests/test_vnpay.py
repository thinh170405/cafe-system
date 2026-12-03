"""Exercise Sandbox messages locally with a disposable key and rolled-back rows."""

import hashlib
import hmac
from collections.abc import AsyncIterator
from decimal import Decimal
from secrets import token_hex
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import HttpUrl, SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.routes import get_service
from app.clients import vnpay
from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.models.domain import invoices, payments, snapshots
from app.models.events import outbox
from app.repositories.payments import PaymentRepository
from app.services.payments import PaymentService


def mac(secret: str, text: str) -> str:
    return hmac.new(secret.encode(), text.encode(), hashlib.sha512).hexdigest()


def signed(secret: str, fields: dict[str, str]) -> dict[str, str]:
    return {**fields, "vnp_SecureHash": mac(secret, urlencode(sorted(fields.items())))}


@pytest.fixture
def merchant(monkeypatch: pytest.MonkeyPatch) -> str:
    key = token_hex(32)
    monkeypatch.setattr(settings, "vnpay_tmn_code", "TESTCAFE")
    monkeypatch.setattr(settings, "vnpay_hash_secret", SecretStr(key))
    monkeypatch.setattr(
        settings,
        "vnpay_pay_url",
        HttpUrl("https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"),
    )
    monkeypatch.setattr(
        settings,
        "vnpay_return_url",
        HttpUrl("https://merchant.example/api/payments/vnpay/return"),
    )
    return key


def test_checkout_signature_amount_and_validity(merchant: str) -> None:
    ref = uuid4()
    url = urlsplit(vnpay.checkout(ref, Decimal("29000"), "192.0.2.1"))
    assert url.scheme == "https" and url.hostname == "sandbox.vnpayment.vn"
    encoded, digest = url.query.rsplit("&vnp_SecureHash=", 1)
    assert digest == mac(merchant, encoded)
    fields = dict(parse_qsl(encoded))
    assert fields["vnp_Amount"] == "2900000" and fields["vnp_TxnRef"] == ref.hex
    assert "vnp_BankCode" not in fields
    assert fields["vnp_ExpireDate"] > fields["vnp_CreateDate"]


@pytest.mark.integration
@pytest.mark.parametrize("success", [True, False])
async def test_sandbox_ipn_transaction(merchant: str, success: bool) -> None:
    test_engine = create_async_engine(engine.url)
    try:
        async with test_engine.connect() as conn:
            await conn.begin()
            async with AsyncSession(bind=conn) as session:

                async def service() -> AsyncIterator[PaymentService]:
                    yield PaymentService(PaymentRepository(session))

                app.dependency_overrides[get_service] = service
                try:
                    await check_ipn(session, merchant, success)
                finally:
                    del app.dependency_overrides[get_service]
            await conn.rollback()
    finally:
        await test_engine.dispose()


async def check_ipn(session: AsyncSession, secret: str, success: bool) -> None:
    order = uuid4()
    await session.execute(
        snapshots.insert().values(
            order_id=order, status="SERVED", total=29000, items_json=[]
        )
    )
    headers = {
        "X-User-Id": str(uuid4()),
        "X-User-Role": "cashier",
        "Idempotency-Key": uuid4().hex,
    }
    body = {"order_id": str(order), "method": "qr", "provider": "vnpay"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (await client.get("/payments/vnpay/config", headers=headers)).json()[
            "enabled"
        ]
        create = await client.post("/payments", headers=headers, json=body)
        assert create.status_code == 200, create.text
        row = create.json()
        assert row["checkout_url"] and row["status"] == "pending"
        assert (
            await client.post("/payments", headers=headers, json=body)
        ).json() == row
        assert (
            await client.post(
                "/payments", headers=headers, json={**body, "provider": None}
            )
        ).status_code == 409
        assert (
            await client.get(f"/payments/orders/{order}/active", headers=headers)
        ).json()["id"] == row["id"]
        assert (
            await client.post(
                f"/payments/{row['id']}/qr-callback", json={"status": "completed"}
            )
        ).status_code == 409
        assert (
            await client.post(f"/payments/{row['id']}/reconcile")
        ).status_code == 401
        params = {
            "vnp_TmnCode": "TESTCAFE",
            "vnp_TxnRef": UUID(row["id"]).hex,
            "vnp_Amount": "2900000",
            "vnp_TransactionStatus": "00" if success else "02",
            "vnp_ResponseCode": "00" if success else "24",
        }
        path = "/payments/vnpay/ipn"
        callback = signed(secret, params)
        assert (
            await client.get("/payments/vnpay/return", params=callback)
        ).status_code == 200
        assert (await client.get(path, params={**callback, "vnp_Amount": "1"})).json()[
            "RspCode"
        ] == "97"
        assert (
            await client.get(
                path, params=signed(secret, {**params, "vnp_TmnCode": "OTHER"})
            )
        ).json()["RspCode"] == "97"
        assert (
            await client.get(path, params=signed(secret, {**params, "vnp_Amount": "5"}))
        ).json()["RspCode"] == "04"
        assert (
            await client.get(
                path, params=signed(secret, {**params, "vnp_TxnRef": uuid4().hex})
            )
        ).json()["RspCode"] == "01"
        assert (
            await client.get(
                path, params=signed(secret, {**params, "vnp_TransactionStatus": "01"})
            )
        ).json()["RspCode"] == "99"
        assert (
            await client.get(f"/invoices/{order}", headers=headers)
        ).status_code == 404
        assert (await client.get(path, params=callback)).json()["RspCode"] == "00"
        assert (await client.get(path, params=callback)).json()["RspCode"] == "02"
        result = (await client.get("/payments/" + row["id"], headers=headers)).json()
        assert result["status"] == ("completed" if success else "failed")
        assert (
            await client.get(f"/invoices/{order}", headers=headers)
        ).status_code == (200 if success else 404)
        events = (
            await session.scalars(
                select(outbox.c.event_type).where(
                    outbox.c.payload["payload"]["order_id"].astext == str(order)
                )
            )
        ).all()
        assert events == ["payment.completed" if success else "payment.failed"]
        count = await session.scalar(
            select(func.count())
            .select_from(payments)
            .where(payments.c.order_id == order)
        )
        assert count == 1
        count = await session.scalar(
            select(func.count())
            .select_from(invoices)
            .where(invoices.c.order_id == order)
        )
        assert count == int(success)
        if not success:
            retry = await client.post(
                "/payments",
                headers={**headers, "Idempotency-Key": uuid4().hex},
                json=body,
            )
            assert (
                retry.json()["id"] != row["id"] and retry.json()["status"] == "pending"
            )


@pytest.mark.parametrize("tampered", [False, True])
async def test_reconciliation_verifies_gateway_response(
    merchant: str, monkeypatch: pytest.MonkeyPatch, tampered: bool
) -> None:
    import json
    from fastapi import HTTPException

    ref = uuid4()
    amount = Decimal("29000")
    url = vnpay.checkout(ref, amount, "192.0.2.1")
    created = dict(parse_qsl(urlsplit(url).query))["vnp_CreateDate"]

    def reply(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        fields = (
            "RequestId",
            "Version",
            "Command",
            "TmnCode",
            "TxnRef",
            "TransactionDate",
            "CreateDate",
            "IpAddr",
            "OrderInfo",
        )
        assert payload["vnp_SecureHash"] == mac(
            merchant, "|".join(payload["vnp_" + f] for f in fields)
        )
        assert payload["vnp_TransactionDate"] == created
        values = [
            "abc",
            "querydr",
            "00",
            "OK",
            "TESTCAFE",
            ref.hex,
            "2900000",
            "NCB",
            "20260101000000",
            "123",
            "01",
            "00",
            "Cafe",
            "",
            "",
        ]
        result = dict(
            zip(("vnp_" + k for k in vnpay.QUERY_RESPONSE_FIELDS), values, strict=True)
        )
        result["vnp_SecureHash"] = mac(merchant, "|".join(values))
        if tampered:
            result["vnp_TransactionStatus"] = "02"
        return httpx.Response(200, json=result)

    client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    monkeypatch.setattr(vnpay.httpx, "AsyncClient", lambda **_: client)
    if tampered:
        with pytest.raises(HTTPException, match="VNPAY_INVALID_RESULT"):
            await vnpay.query_status(ref, amount, url, "192.0.2.1")
    else:
        assert await vnpay.query_status(ref, amount, url, "192.0.2.1") == "00"
