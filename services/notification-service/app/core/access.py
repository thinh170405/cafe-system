from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException


def failure(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def actor(user_id: Annotated[UUID | None, Header(alias="X-User-Id")] = None) -> UUID:
    if user_id is None:
        raise failure(401, "UNAUTHORIZED", "Authentication required")
    return user_id


def require_roles(*roles: str) -> Callable[..., None]:
    def check(
        user: Annotated[UUID, Depends(actor)],
        role: Annotated[str | None, Header(alias="X-User-Role")] = None,
    ) -> None:
        if role not in roles:
            raise failure(403, "FORBIDDEN", "Role not permitted")

    return check


all_roles = ("admin", "manager", "cashier", "waiter", "barista")
