from uuid import uuid4

from redis.asyncio import Redis

from app.core.config import settings

redis = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_timeout=2,
    socket_connect_timeout=2,
)


async def generation() -> str:
    return await redis.get("menu:products:generation") or "initial"


async def invalidate() -> None:
    """Invalidate all list variants, including concurrent cache fills."""
    await redis.set("menu:products:generation", uuid4().hex)
