import asyncio
from typing import Annotated
import httpx
from fastapi import APIRouter, Depends, Header, WebSocket, WebSocketDisconnect
from app.core.access import actor
from app.repositories.feed import subscribe
from app.schemas.notifications import Channel, Notification
from app.services.notifications import allowed, history, verify

router = APIRouter(prefix="/notifications")


@router.get("/recent", dependencies=[Depends(actor)])
async def recent(
    channel: Channel, role: Annotated[str, Header(alias="X-User-Role")]
) -> list[Notification]:
    return await history(role, channel)


async def wait_for_disconnect(socket: WebSocket) -> None:
    while True:
        if (await socket.receive())["type"] == "websocket.disconnect":
            return


@router.websocket("/ws")
async def websocket(socket: WebSocket, token: str, channel: Channel) -> None:
    try:
        role = await verify(token)
    except httpx.HTTPError:
        await socket.close(code=1013)
        return
    if role is None or not allowed(role, channel):
        await socket.close(code=1008)
        return
    async with subscribe(channel) as subscription:
        await socket.accept()

        async def forward() -> None:
            async for message in subscription.listen():
                if message["type"] == "message":
                    await socket.send_text(message["data"])

        tasks = [
            asyncio.create_task(forward()),
            asyncio.create_task(wait_for_disconnect(socket)),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except WebSocketDisconnect:
            pass
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
