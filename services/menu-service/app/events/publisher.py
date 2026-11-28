from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from aio_pika import DeliveryMode, ExchangeType, Message
from pydantic import BaseModel

from app.core.broker import broker_connection
from app.core.config import settings
from app.core.http import correlation_id


class ProductUpdated(BaseModel):
    product_id: UUID
    is_available: bool
    base_price: Decimal


class Envelope(BaseModel):
    event_id: UUID
    event_type: str
    occurred_at: datetime
    correlation_id: str
    producer: str
    version: int = 1
    payload: ProductUpdated


async def publish_update(payload: ProductUpdated) -> None:
    """Publish a persistent product.updated event to the topic exchange."""
    event = Envelope(
        event_id=uuid4(),
        event_type="product.updated",
        occurred_at=datetime.now(timezone.utc),
        correlation_id=correlation_id.get(),
        producer=settings.service_name,
        payload=payload,
    )
    async with broker_connection() as connection:
        async with connection.channel() as channel:
            exchange = await channel.declare_exchange(
                "cafe.events", ExchangeType.TOPIC, durable=True
            )
            await exchange.publish(
                Message(
                    event.model_dump_json().encode(),
                    content_type="application/json",
                    message_id=str(event.event_id),
                    correlation_id=event.correlation_id,
                    delivery_mode=DeliveryMode.PERSISTENT,
                ),
                routing_key=event.event_type,
            )
