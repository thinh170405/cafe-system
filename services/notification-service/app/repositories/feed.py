from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from redis.asyncio.client import PubSub
from redis.asyncio import Redis
from app.core.config import settings
from app.schemas.notifications import Channel, Notification

redis = Redis.from_url(
    settings.redis_url, decode_responses=True, socket_connect_timeout=3
)

# Redis executes the entire script before handling another consumer or publisher.
PUBLISH = """
if redis.call('SADD', KEYS[1], ARGV[1]) == 0 then return 0 end
for i = 2, #KEYS do
    redis.call('LPUSH', KEYS[i], ARGV[2])
    redis.call('LTRIM', KEYS[i], 0, 49)
    redis.call('PUBLISH', KEYS[i], ARGV[2])
end
return 1
"""


def feed_key(channel: Channel) -> str:
    return f"notifications:{channel}"


async def publish(channels: tuple[Channel, ...], notice: Notification) -> None:
    keys = ["notifications:processed", *(feed_key(channel) for channel in channels)]
    await redis.eval(
        PUBLISH, len(keys), *keys, str(notice.event_id), notice.model_dump_json()
    )


async def recent(channel: Channel) -> list[Notification]:
    return [
        Notification.model_validate_json(raw)
        for raw in await redis.lrange(feed_key(channel), 0, 49)
    ]


@asynccontextmanager
async def subscribe(channel: Channel) -> AsyncIterator[PubSub]:
    """Wait for Redis to acknowledge the subscription before accepting the client."""
    async with redis.pubsub() as subscription:
        await subscription.subscribe(feed_key(channel))
        await subscription.get_message(ignore_subscribe_messages=False, timeout=None)
        yield subscription
