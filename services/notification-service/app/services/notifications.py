from app.core.access import failure
import httpx
from app.core.config import settings
from app.repositories import feed
from app.schemas.notifications import Channel, Event, Notification

ROLES = {
    "admin": {"admin", "bar", "floor"},
    "manager": {"admin", "floor"},
    "barista": {"bar"},
    "cashier": {"floor"},
    "waiter": {"floor"},
}
CHANNELS: dict[str, tuple[Channel, ...]] = {
    "order.confirmed": ("bar",),
    "order.ready": ("floor",),
    "order.rejected": ("floor",),
    "stock.low": ("admin", "floor"),
    "payment.completed": ("floor",),
}


def allowed(role: str, channel: Channel) -> bool:
    return channel in ROLES.get(role, set())


async def verify(token: str) -> str | None:
    async with httpx.AsyncClient(timeout=3) as client:
        response = await client.get(
            settings.auth_verify_url, headers={"Authorization": f"Bearer {token}"}
        )
    if response.status_code in (401, 403):
        return None
    response.raise_for_status()
    return response.headers.get("X-User-Role")


def render(event: Event) -> Notification:
    p = event.payload
    match event.event_type:
        case "order.confirmed":
            message = f"{p['table_name']} có đơn mới cần pha chế."
        case "order.ready":
            message = f"Đơn {p['table_name']} đã sẵn sàng phục vụ."
        case "order.rejected":
            message = f"Đơn {p['table_name']} bị từ chối ({p['reason']})."
        case "stock.low":
            message = f"{p['name']} còn {p['stock_quantity']}, ngưỡng tối thiểu {p['min_stock']}."
        case "payment.completed":
            message = f"Đã thanh toán đơn {p['order_id']}."
        case _:
            raise ValueError("Unsupported event type")
    return Notification(
        **event.model_dump(
            include={
                "event_id",
                "event_type",
                "occurred_at",
                "correlation_id",
                "payload",
            }
        ),
        message=message,
    )


async def deliver(event: Event) -> None:
    await feed.publish(CHANNELS[event.event_type], render(event))


async def history(role: str, channel: Channel) -> list[Notification]:
    if not allowed(role, channel):
        raise failure(403, "FORBIDDEN", "Role cannot read this channel")
    return await feed.recent(channel)
