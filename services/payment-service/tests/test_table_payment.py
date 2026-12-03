"""One table bill, fresh QR attempts, and one settlement for all orders."""

import hashlib
import hmac
from decimal import Decimal
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from pydantic import HttpUrl, SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import settings
from app.core.database import engine
from app.models.domain import payments, table_invoices, table_payments
from app.models.events import outbox
from app.repositories.payments import PaymentRepository
from app.schemas.payments import CreateTablePayment
from app.services.payments import PaymentService


@pytest.mark.integration
@pytest.mark.asyncio
async def test_table_qr_replacement_and_group_invoice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "sandbox-only-test-secret"
    monkeypatch.setattr(settings, "vnpay_tmn_code", "TESTCAFE")
    monkeypatch.setattr(settings, "vnpay_hash_secret", SecretStr(secret))
    monkeypatch.setattr(
        settings, "vnpay_return_url", HttpUrl("https://example.test/return")
    )
    table_id, first_order, second_order, actor = (uuid4() for _ in range(4))
    orders = [
        {"id": str(first_order), "status": "SERVED", "subtotal": "29000", "items": []},
        {"id": str(second_order), "status": "SERVED", "subtotal": "39000", "items": []},
    ]

    async def bill(self, table_id_arg, user, lock=False):
        assert table_id_arg == table_id and user == actor and lock
        return {"orders": orders, "total": "68000"}

    monkeypatch.setattr(PaymentService, "table_bill", bill)
    test_engine = create_async_engine(engine.url)
    try:
        async with test_engine.connect() as conn:
            await conn.begin()
            async with AsyncSession(bind=conn) as session:
                service = PaymentService(PaymentRepository(session))
                legacy_ids = [uuid4(), uuid4()]
                for index, order_id in enumerate((first_order, second_order)):
                    await session.execute(
                        payments.insert().values(
                            id=legacy_ids[index],
                            order_id=order_id,
                            amount=orders[index]["subtotal"],
                            method="qr",
                            status="pending",
                            idempotency_key=uuid4().hex,
                            paid_by=actor,
                        )
                    )
                request = CreateTablePayment(table_id=table_id, method="vnpay")
                first = await service.create_table(
                    request, uuid4().hex, actor, "127.0.0.1"
                )
                for legacy_id in legacy_ids:
                    assert (await service.repo.get(legacy_id))["status"] == "failed"
                second = await service.create_table(
                    request, uuid4().hex, actor, "127.0.0.1"
                )
                assert first["id"] != second["id"]
                assert first["checkout_url"] != second["checkout_url"]
                assert (await service.get_table_payment(first["id"]))[
                    "status"
                ] == "superseded"
                assert (await service.get_table_payment(second["id"]))[
                    "status"
                ] == "pending"

                def callback(key):
                    fields = {
                        "vnp_TmnCode": "TESTCAFE",
                        "vnp_TxnRef": key.hex,
                        "vnp_Amount": "6800000",
                        "vnp_TransactionStatus": "00",
                        "vnp_ResponseCode": "00",
                    }
                    signed = urlencode(sorted(fields.items()))
                    fields["vnp_SecureHash"] = hmac.new(
                        secret.encode(), signed.encode(), hashlib.sha512
                    ).hexdigest()
                    return list(fields.items())

                assert (await service.vnpay_ipn(callback(first["id"])))[
                    "RspCode"
                ] == "02"
                assert (await service.vnpay_ipn(callback(second["id"])))[
                    "RspCode"
                ] == "00"
                assert (await service.vnpay_ipn(callback(second["id"])))[
                    "RspCode"
                ] == "02"
                invoice = await service.table_invoice(second["id"])
                assert invoice["total"] == Decimal(68000)
                assert len(invoice["orders_json"]) == 2
                history = await service.history(actor, "cashier", None, 1, 20)
                assert history.total_count == 3
                assert history.total_received == Decimal(68000)
                grouped = next(
                    item for item in history.items if item.table_id == table_id
                )
                assert grouped.order_count == 2
                assert (
                    await session.scalar(
                        select(func.count()).select_from(table_invoices)
                    )
                    >= 1
                )
                assert (
                    await session.scalar(
                        select(func.count())
                        .select_from(table_payments)
                        .where(table_payments.c.table_id == table_id)
                    )
                    == 2
                )
                rows = (
                    (
                        await session.execute(
                            select(outbox.c.payload).where(
                                outbox.c.event_type == "payment.completed"
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                related = [
                    row["payload"]
                    for row in rows
                    if row["payload"].get("table_payment_id") == str(second["id"])
                ]
                assert {item["order_id"] for item in related} == {
                    str(first_order),
                    str(second_order),
                }
            await conn.rollback()
    finally:
        await test_engine.dispose()
