import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator
from app.api.routes import router
from app.core.access import failure
from app.core.config import settings
from app.core.http import configure_http
from app.events.consumer import listen
from app.repositories.feed import redis

consumer_ready = asyncio.Event()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(listen(consumer_ready))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await redis.aclose()


app = FastAPI(title=settings.service_name, lifespan=lifespan)
app.include_router(router)
configure_http(app)
Instrumentator().instrument(app).expose(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> dict[str, str]:
    if not consumer_ready.is_set():
        raise failure(503, "DEPENDENCY_UNAVAILABLE", "Notification queue unavailable")
    try:
        await asyncio.wait_for(redis.ping(), timeout=2)
    except Exception as exc:
        raise failure(503, "DEPENDENCY_UNAVAILABLE", "Redis unavailable") from exc
    return {"status": "ready"}
