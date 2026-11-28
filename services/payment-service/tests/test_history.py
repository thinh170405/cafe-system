from collections.abc import AsyncIterator
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from app.api.routes import get_service
from app.core.database import sessions
from app.main import app
from app.models.domain import invoices, payments
from app.repositories.payments import PaymentRepository
from app.services.payments import PaymentService


@pytest.mark.integration
@pytest.mark.asyncio
async def test_history_totals_scope_and_local_settlement_day() -> None:
    """A pending QR that settles after midnight belongs to the next cash-up."""
    cashier, other = uuid4(), uuid4()
    before = datetime(2042, 2, 2, 16, 59, tzinfo=timezone.utc)
    after = datetime(2042, 2, 2, 17, 0, tzinfo=timezone.utc)
    async with sessions() as session:

        async def payment(
            user: UUID,
            amount: int,
            method: str,
            status: str,
            created: datetime,
            issued: datetime | None = None,
        ) -> UUID:
            key, order = uuid4(), uuid4()
            await session.execute(
                payments.insert().values(
                    id=key,
                    order_id=order,
                    paid_by=user,
                    idempotency_key=str(key),
                    amount=amount,
                    method=method,
                    status=status,
                    created_at=created,
                )
            )
            if issued:
                await session.execute(
                    invoices.insert().values(
                        id=uuid4(),
                        order_id=order,
                        payment_id=key,
                        total=amount,
                        issued_at=issued,
                        items_json=[],
                    )
                )
            return key

        await payment(cashier, 90, "cash", "completed", before, before)
        qr = await payment(cashier, 70, "qr", "completed", before, after)
        await payment(cashier, 30, "cash", "completed", after, after)
        await payment(cashier, 123, "qr", "failed", after)
        await payment(cashier, 456, "qr", "pending", after)
        other_payment = await payment(other, 200, "cash", "completed", after, after)

        async def service() -> AsyncIterator[PaymentService]:
            yield PaymentService(PaymentRepository(session))

        app.dependency_overrides[get_service] = service
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                headers = {"X-User-Id": str(cashier), "X-User-Role": "cashier"}
                url = "/payments?day=2042-02-03"
                ids = []
                for page in (1, 2, 3):
                    response = await client.get(
                        url + f"&page={page}&page_size=2", headers=headers
                    )
                    assert response.status_code == 200, response.text
                    result = response.json()
                    assert result["total_count"] == 4
                    assert Decimal(result["total_received"]) == 100
                    assert Decimal(result["cash_received"]) == 30
                    assert Decimal(result["qr_received"]) == 70
                    assert len(result["items"]) == (2 if page < 3 else 0)
                    ids.extend(row["id"] for row in result["items"])
                assert len(set(ids)) == 4 and str(qr) in ids
                assert str(other_payment) not in ids
                all_days = (await client.get("/payments", headers=headers)).json()
                assert Decimal(all_days["total_received"]) == 190
                empty = (
                    await client.get("/payments?day=2042-02-01", headers=headers)
                ).json()
                assert empty["items"] == [] and Decimal(empty["total_received"]) == 0
                admin = (
                    await client.get(url, headers={**headers, "X-User-Role": "admin"})
                ).json()
                assert str(other_payment) in {r["id"] for r in admin["items"]}
                assert Decimal(admin["total_received"]) == 300
                assert (await client.get(url)).status_code == 401
                for role in ("waiter", "barista"):
                    assert (
                        await client.get(url, headers={**headers, "X-User-Role": role})
                    ).status_code == 403
                assert (
                    await client.get("/payments?page=0", headers=headers)
                ).status_code == 422
        finally:
            del app.dependency_overrides[get_service]
            await session.rollback()
