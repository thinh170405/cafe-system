from datetime import datetime, timezone
from uuid import uuid4
from app.schemas.notifications import Event
from app.services.notifications import allowed, render


def test_channel_roles() -> None:
    assert allowed("admin", "bar") and allowed("admin", "admin")
    assert allowed("barista", "bar") and not allowed("barista", "floor")
    assert allowed("cashier", "floor") and not allowed("waiter", "admin")


def test_payment_message() -> None:
    order_id = str(uuid4())
    event = Event(
        event_id=uuid4(),
        event_type="payment.completed",
        occurred_at=datetime.now(timezone.utc),
        correlation_id="test",
        producer="payment-service",
        version=1,
        payload={"order_id": order_id},
    )
    assert order_id in render(event).message
