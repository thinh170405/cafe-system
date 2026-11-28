import asyncio
import aio_pika
from app.core.config import settings
from app.core.http import correlation_id, logger
from app.schemas.notifications import Event
from app.services.notifications import CHANNELS, deliver

MAX_RETRIES = 3


async def process(message: aio_pika.abc.AbstractIncomingMessage) -> None:
    try:
        event = Event.model_validate_json(message.body)
    except ValueError:
        await message.reject(requeue=False)
        return
    token = correlation_id.set(event.correlation_id)
    try:
        for attempt in range(MAX_RETRIES + 1):
            try:
                await deliver(event)
            except Exception:
                logger.exception(
                    "Failed notification %s on attempt %s", event.event_id, attempt + 1
                )
                if attempt == MAX_RETRIES:
                    await message.reject(requeue=False)
                else:
                    await asyncio.sleep(2**attempt)
            else:
                await message.ack()
                return
    finally:
        correlation_id.reset(token)


async def listen(ready: asyncio.Event) -> None:
    while True:
        try:
            async with await aio_pika.connect(
                settings.rabbitmq_url, timeout=4
            ) as connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=1)
                exchange = await channel.declare_exchange(
                    "cafe.events", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dlx = await channel.declare_exchange(
                    "cafe.dlx", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead = await channel.declare_queue("cafe.dead_letter", durable=True)
                await dead.bind(dlx, routing_key="#")
                queue = await channel.declare_queue(
                    "notification.events",
                    durable=True,
                    arguments={"x-dead-letter-exchange": "cafe.dlx"},
                )
                for kind in CHANNELS:
                    await queue.bind(exchange, routing_key=kind)
                async with queue.iterator() as messages:
                    ready.set()
                    async for message in messages:
                        await process(message)
        except Exception:
            logger.exception("Notification consumer disconnected")
        finally:
            ready.clear()
        await asyncio.sleep(1)
