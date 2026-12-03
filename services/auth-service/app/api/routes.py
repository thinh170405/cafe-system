from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.models.user import Role, User
from app.repositories.users import Users
from app.schemas.user import (
    AccessToken,
    CreateUser,
    Login,
    Refresh,
    TokenPair,
    UpdateUser,
    UserView,
)
from app.services.auth import Auth, unauthorized

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def get_auth(session: Annotated[AsyncSession, Depends(get_session)]) -> Auth:
    return Auth(Users(session))


AuthDep = Annotated[Auth, Depends(get_auth)]


async def current_user(
    auth: AuthDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise unauthorized()
    return await auth.authenticate(credentials.credentials)


CurrentUser = Annotated[User, Depends(current_user)]


def admin(user: CurrentUser) -> None:
    if user.role != Role.admin:
        raise HTTPException(
            403, {"code": "FORBIDDEN", "message": "Admin role required"}
        )


@router.post("/auth/login")
async def login(data: Login, auth: AuthDep) -> TokenPair:
    return await auth.login(data)


@router.post("/auth/refresh")
async def refresh(data: Refresh, auth: AuthDep) -> AccessToken:
    return await auth.refresh(data.refresh_token)


@router.get("/auth/verify", include_in_schema=False)
async def verify(user: CurrentUser) -> Response:
    return Response(headers={"X-User-Id": str(user.id), "X-User-Role": user.role.value})


@router.get("/auth/me", response_model=UserView)
async def me(user: CurrentUser) -> User:
    return user


@router.post("/auth/logout", status_code=204)
async def logout(user: CurrentUser, auth: AuthDep) -> None:
    await auth.logout(user)


@router.post(
    "/users", response_model=UserView, status_code=201, dependencies=[Depends(admin)]
)
async def create_user(data: CreateUser, auth: AuthDep) -> User:
    return await auth.create(data)


@router.get("/users", response_model=list[UserView], dependencies=[Depends(admin)])
async def list_users(auth: AuthDep) -> Sequence[User]:
    return await auth.list()


@router.patch(
    "/users/{user_id}", response_model=UserView, dependencies=[Depends(admin)]
)
async def update_user(user_id: UUID, data: UpdateUser, auth: AuthDep) -> User:
    return await auth.update(user_id, data)
