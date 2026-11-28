from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import aio_pika
from aio_pika.abc import AbstractConnection

from app.core.config import settings


@asynccontextmanager
async def broker_connection() -> AsyncIterator[AbstractConnection]:
    """Open an AMQP connection and close it even when the operation fails."""
    connection = await aio_pika.connect(settings.rabbitmq_url, timeout=2)
    async with connection:
        yield connection
