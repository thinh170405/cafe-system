import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app.clients.menu import menu
from app.services.orders import expire_pending, handle_order_event
from app.api.metrics import router as metrics_router
from app.api.routes import router, guest_router
from app.events.worker import work
from app.core.broker import broker_connection
from app.core.config import settings
from app.core.database import engine
from app.core.http import configure_http


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await menu.start()
    tasks = [
        asyncio.create_task(
            work(
                "order.inventory_events",
                handle_order_event,
            )
        ),
        asyncio.create_task(expire_pending()),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await menu.close()
        await engine.dispose()


app = FastAPI(title=settings.service_name, lifespan=lifespan)
app.include_router(router)
app.include_router(guest_router)
configure_http(app)
app.include_router(metrics_router)
Instrumentator().instrument(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def check_dependencies() -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    async with broker_connection():
        pass


@app.get("/health/ready")
async def ready() -> dict[str, str]:
    try:
        await asyncio.wait_for(check_dependencies(), timeout=4)
    except Exception as exc:
        raise HTTPException(
            503, {"code": "DEPENDENCY_UNAVAILABLE", "message": "Service is not ready"}
        ) from exc
    return {"status": "ready"}
