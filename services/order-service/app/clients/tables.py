from uuid import UUID

import httpx

from app.core.access import failure
from app.core.config import settings


async def verify_guest(token: str) -> tuple[UUID, UUID]:
    try:
        async with httpx.AsyncClient(
            base_url=settings.table_service_url, timeout=3
        ) as client:
            response = await client.get(
                "/table-sessions/guest/verify", headers={"X-Guest-Token": token}
            )
    except httpx.RequestError as exc:
        raise failure(503, "TABLE_UNAVAILABLE", "Table service unavailable") from exc
    if response.status_code != 200:
        raise failure(401, "GUEST_UNAUTHORIZED", "Guest session expired or closed")
    data = response.json()
    return UUID(data["table_id"]), UUID(data["table_session_id"])


async def verify_session(table_id: UUID, session_id: UUID) -> None:
    current = await current_session(table_id)
    if (
        current is None
        or current["id"] != str(session_id)
        or current["status"] != "OPEN"
    ):
        raise failure(409, "TABLE_NOT_OPEN", "Table is not accepting orders")


async def current_session(table_id: UUID) -> dict | None:
    try:
        async with httpx.AsyncClient(
            base_url=settings.table_service_url, timeout=3
        ) as client:
            response = await client.get(
                f"/table-sessions/{table_id}/current",
                headers={"X-User-Id": str(UUID(int=0)), "X-User-Role": "waiter"},
            )
    except httpx.RequestError as exc:
        raise failure(503, "TABLE_UNAVAILABLE", "Table service unavailable") from exc
    if response.status_code != 200:
        raise failure(503, "TABLE_UNAVAILABLE", "Table service unavailable")
    return response.json()
