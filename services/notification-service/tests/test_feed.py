from contextlib import aclosing
from uuid import uuid4
from redis.asyncio import Redis
from app.core.config import settings
from app.repositories.feed import PUBLISH


async def test_redis_deduplication_and_history_limit() -> None:
    prefix = f"notification-test:{uuid4()}"
    seen, floor, admin = (f"{prefix}:{part}" for part in ("seen", "floor", "admin"))
    async with aclosing(
        Redis.from_url(settings.redis_url, decode_responses=True)
    ) as client:
        try:
            for number in range(53):
                keys_and_args = (seen, floor, admin, str(number), str(number))
                assert await client.eval(PUBLISH, 3, *keys_and_args) == 1
                assert await client.eval(PUBLISH, 3, *keys_and_args) == 0
            history = [str(number) for number in range(52, 2, -1)]
            assert await client.lrange(floor, 0, -1) == history
            assert await client.lrange(admin, 0, -1) == history
        finally:
            await client.delete(seen, floor, admin)
