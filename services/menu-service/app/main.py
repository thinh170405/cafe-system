import asyncio

from fastapi import FastAPI, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app.api.routes import router, guest_router
from app.core.cache import redis
from app.core.broker import broker_connection
from app.core.config import settings
from app.core.database import engine
from app.core.http import configure_http

app = FastAPI(title=settings.service_name)
app.include_router(router)
app.include_router(guest_router)
configure_http(app)
Instrumentator().instrument(app).expose(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def check_dependencies() -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    async with broker_connection():
        await redis.ping()


@app.get("/health/ready")
async def ready() -> dict[str, str]:
    try:
        await asyncio.wait_for(check_dependencies(), timeout=4)
    except Exception as exc:
        raise HTTPException(
            503, {"code": "DEPENDENCY_UNAVAILABLE", "message": "Service is not ready"}
        ) from exc
    return {"status": "ready"}
