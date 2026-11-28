"""Exercise the payment worker against PostgreSQL and a disposable RabbitMQ vhost."""

import asyncio
import subprocess
from collections import defaultdict
from contextlib import suppress
from pathlib import Path
from time import monotonic
from uuid import UUID, uuid4


def test_retry_and_dead_letter() -> None:
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "payment-service", "python", "-"],
        input=Path(__file__).read_bytes(),
        capture_output=True,
        timeout=100,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")


async def probe() -> None:
    import aio_pika
    import httpx
    from sqlalchemy import delete, select
    from yarl import URL
    from app.core.config import settings
    from app.core.database import sessions
    from app.events.worker import Event, consume
    from app.models.domain import snapshots
    from app.models.events import processed_events
    from app.repositories.store import Store
    from app.services.payments import handle_status

    broker = URL(settings.rabbitmq_url)
    vhost = "retry-test-" + uuid4().hex
    admin_url = f"http://{broker.host}:15672/api/"
    attempts: dict[UUID, list[float]] = defaultdict(list)
    success, poison, barrier = (uuid4() for _ in range(3))
    orders = {key: uuid4() for key in (success, poison, barrier)}
    finished = asyncio.Event()

    async def handler(store: Store, event: Event) -> None:
        attempts[event.event_id].append(monotonic())
        assert (
            await store.one(
                select(snapshots).where(snapshots.c.order_id == orders[event.event_id])
            )
            is None
        )
        await handle_status(store, event)
        if event.event_id == poison or (
            event.event_id == success and len(attempts[success]) < 3
        ):
            raise RuntimeError("Injected failure after database write")
        if event.event_id == barrier:
            finished.set()

    async with httpx.AsyncClient(
        base_url=admin_url, auth=(broker.user, broker.password), timeout=10
    ) as api:
        (await api.put("vhosts/" + vhost, json={})).raise_for_status()
        try:
            (
                await api.put(
                    f"permissions/{vhost}/{broker.user}",
                    json={"configure": ".*", "read": ".*", "write": ".*"},
                )
            ).raise_for_status()
            async with await aio_pika.connect(
                str(broker.with_path("/" + vhost))
            ) as connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=1)
                dlx = await channel.declare_exchange(
                    "cafe.dlx", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead = await channel.declare_queue("cafe.dead_letter", durable=True)
                await dead.bind(dlx, routing_key="#")
                inbox = await channel.declare_queue(
                    "payment.order_events",
                    durable=True,
                    arguments={"x-dead-letter-exchange": "cafe.dlx"},
                )
                worker = asyncio.create_task(consume(inbox, handler))
                try:
                    for key in (success, success, poison, barrier):
                        event = Event(
                            event_id=key,
                            event_type="order.status_changed",
                            correlation_id=vhost,
                            producer="order-service",
                            payload={
                                "order_id": str(orders[key]),
                                "new_status": "SERVED",
                                "items": [],
                                "total": "23.00",
                            },
                        )
                        await channel.default_exchange.publish(
                            aio_pika.Message(event.model_dump_json().encode()),
                            routing_key=inbox.name,
                        )
                    await asyncio.wait_for(finished.wait(), timeout=45)
                    assert len(attempts[success]) == 3 and len(attempts[poison]) == 4
                    for index, (before, after) in enumerate(
                        zip(attempts[poison], attempts[poison][1:])
                    ):
                        assert after - before >= 2**index - 0.05
                    message = await dead.get(timeout=5)
                    assert message is not None
                    assert Event.model_validate_json(message.body).event_id == poison
                    assert message.headers["x-death"][0]["reason"] == "rejected"
                    await message.ack()
                    assert await dead.get(fail=False) is None
                    async with sessions() as session:
                        ids = set(
                            await session.scalars(
                                select(snapshots.c.order_id).where(
                                    snapshots.c.order_id.in_(
                                        [orders[success], orders[poison]]
                                    )
                                )
                            )
                        )
                        assert ids == {orders[success]}
                        persisted = set(
                            await session.scalars(
                                select(processed_events.c.event_id).where(
                                    processed_events.c.event_id.in_([success, poison])
                                )
                            )
                        )
                        assert persisted == {success}
                finally:
                    worker.cancel()
                    with suppress(asyncio.CancelledError):
                        await worker
        finally:
            (await api.delete("vhosts/" + vhost)).raise_for_status()
            async with sessions.begin() as session:
                await session.execute(
                    delete(snapshots).where(snapshots.c.order_id.in_(orders.values()))
                )
                await session.execute(
                    delete(processed_events).where(
                        processed_events.c.event_id.in_(orders)
                    )
                )


if __name__ == "__main__":
    asyncio.run(probe())
