import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

import aio_pika
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.core.database import sessions
from app.core.http import correlation_id, logger
from app.models.events import outbox, processed_events
from app.repositories.store import Store

MAX_RETRIES = 3


class Event(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: str
    producer: str
    version: Literal[1] = 1
    payload: dict[str, Any]


Handler = Callable[[Store, Event], Awaitable[None]]


async def enqueue(store: Store, event_type: str, payload: dict[str, Any]) -> None:
    """Persist the complete event envelope in the caller's transaction."""
    event = Event(
        event_type=event_type,
        correlation_id=correlation_id.get() or str(uuid4()),
        producer=settings.service_name,
        payload=payload,
    )
    await store.execute(
        outbox.insert().values(
            id=event.event_id,
            event_type=event_type,
            payload=event.model_dump(mode="json"),
        )
    )


async def relay(exchange: aio_pika.abc.AbstractExchange) -> None:
    while True:
        try:
            async with sessions.begin() as session:
                store = Store(session)
                rows = await store.rows(
                    select(outbox)
                    .where(outbox.c.published_at.is_(None))
                    .order_by(outbox.c.created_at, outbox.c.id)
                    .limit(20)
                    .with_for_update(skip_locked=True)
                )
                for row in rows:
                    envelope = Event.model_validate(row["payload"])
                    await exchange.publish(
                        aio_pika.Message(
                            envelope.model_dump_json().encode(),
                            content_type="application/json",
                            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            message_id=str(envelope.event_id),
                            correlation_id=envelope.correlation_id,
                        ),
                        routing_key=envelope.event_type,
                        timeout=5,
                    )
                    await store.execute(
                        update(outbox)
                        .where(outbox.c.id == envelope.event_id)
                        .values(published_at=func.now())
                    )
        except Exception:
            logger.exception("Outbox relay failed")
        await asyncio.sleep(0.5)


async def consume(queue: aio_pika.abc.AbstractQueue, handler: Handler) -> None:
    async with queue.iterator() as messages:
        async for message in messages:
            try:
                envelope = Event.model_validate_json(message.body)
            except ValueError:
                await message.reject(requeue=False)
                continue
            token = correlation_id.set(envelope.correlation_id)
            try:
                for attempt in range(MAX_RETRIES + 1):
                    try:
                        async with sessions.begin() as session:
                            store = Store(session)
                            inserted = await store.one(
                                insert(processed_events)
                                .values(event_id=envelope.event_id)
                                .on_conflict_do_nothing()
                                .returning(processed_events.c.event_id)
                            )
                            if inserted is not None:
                                await handler(store, envelope)
                    except Exception:
                        logger.exception(
                            "Event %s failed on attempt %d",
                            envelope.event_type,
                            attempt + 1,
                        )
                        if attempt == MAX_RETRIES:
                            await message.reject(requeue=False)
                        else:
                            await asyncio.sleep(2**attempt)
                    else:
                        await message.ack()
                        break
            finally:
                correlation_id.reset(token)


async def work(queue_name: str, handler: Handler) -> None:
    """Run consumer and relay, reconnecting if the broker is unavailable."""
    while True:
        try:
            async with await aio_pika.connect_robust(
                settings.rabbitmq_url, timeout=5
            ) as connection:
                publishing = await connection.channel()
                receiving = await connection.channel()
                await receiving.set_qos(prefetch_count=1)
                exchange = await publishing.declare_exchange(
                    "cafe.events", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead_exchange = await receiving.declare_exchange(
                    "cafe.dlx", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead_queue = await receiving.declare_queue(
                    "cafe.dead_letter", durable=True
                )
                await dead_queue.bind(dead_exchange, routing_key="#")
                routes = {
                    "payment.order_events": ("order.status_changed",),
                    "notification.events": (
                        "order.confirmed",
                        "order.ready",
                        "order.rejected",
                        "stock.low",
                        "payment.completed",
                    ),
                    "order.inventory_events": (
                        "payment.completed",
                        "payment.failed",
                        "inventory.reserved",
                        "inventory.failed",
                    ),
                    "inventory.order_events": (
                        "order.created",
                        "order.items_added",
                        "order.cancelled",
                        "order.rejected",
                        "order.status_changed",
                    ),
                }
                queues = {}
                for name, routing_keys in routes.items():
                    declared = await receiving.declare_queue(
                        name,
                        durable=True,
                        arguments={"x-dead-letter-exchange": "cafe.dlx"},
                    )
                    for key in routing_keys:
                        await declared.bind("cafe.events", routing_key=key)
                    queues[name] = declared
                queue = queues[queue_name]
                async with asyncio.TaskGroup() as group:
                    group.create_task(relay(exchange))
                    group.create_task(consume(queue, handler))
        except Exception:
            logger.exception("AMQP worker disconnected")
            await asyncio.sleep(2)
