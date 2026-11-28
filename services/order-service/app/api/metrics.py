from typing import get_args

from fastapi import APIRouter, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Gauge,
    generate_latest,
)

from app.core.database import sessions
from app.repositories.orders import OrderRepository
from app.schemas.domain import OrderStatus

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Expose current committed order counts, including orders from previous runs."""
    async with sessions() as session:
        counts = await OrderRepository(session).counts_by_status()
    registry = CollectorRegistry()
    gauge = Gauge(
        "cafe_orders", "Current orders grouped by status", ["status"], registry=registry
    )
    for status in get_args(OrderStatus):
        gauge.labels(status).set(counts.get(status, 0))
    return Response(
        content=generate_latest() + generate_latest(registry),
        headers={"Content-Type": CONTENT_TYPE_LATEST},
    )
