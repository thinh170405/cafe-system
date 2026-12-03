from collections.abc import Sequence
from uuid import UUID

import jwt
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.security import (
    TokenKind,
    decode_claims,
    hash_password,
    issue_token,
    verify_password,
)
from app.models.user import User
from app.repositories.users import Users
from app.schemas.user import AccessToken, CreateUser, Login, TokenPair, UpdateUser


def unauthorized() -> HTTPException:
    return HTTPException(
        401,
        {"code": "UNAUTHORIZED", "message": "Invalid credentials or token"},
        headers={"WWW-Authenticate": "Bearer"},
    )


class Auth:
    def __init__(self, users: Users) -> None:
        self.users = users

    async def login(self, data: Login) -> TokenPair:
        user = await self.users.by_name(data.username)
        if (
            user is None
            or not user.is_active
            or not await run_in_threadpool(
                verify_password, data.password, user.password_hash
            )
        ):
            raise unauthorized()
        return TokenPair(
            access_token=issue_token(user.id, user.role, "access", user.token_version),
            refresh_token=issue_token(
                user.id, user.role, "refresh", user.token_version
            ),
        )

    async def authenticate(self, token: str, kind: TokenKind = "access") -> User:
        try:
            user_id, version = decode_claims(token, kind)
        except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
            raise unauthorized() from exc
        user = await self.users.by_id(user_id)
        if user is None or not user.is_active or user.token_version != version:
            raise unauthorized()
        return user

    async def refresh(self, token: str) -> AccessToken:
        user = await self.authenticate(token, "refresh")
        return AccessToken(
            access_token=issue_token(user.id, user.role, "access", user.token_version)
        )

    async def logout(self, user: User) -> None:
        user.token_version += 1
        await self.users.save()

    async def create(self, data: CreateUser) -> User:
        password_hash = await run_in_threadpool(hash_password, data.password)
        try:
            return await self.users.add(
                User(
                    username=data.username,
                    password_hash=password_hash,
                    full_name=data.full_name,
                    role=data.role,
                )
            )
        except IntegrityError as exc:
            raise HTTPException(
                409, {"code": "USERNAME_EXISTS", "message": "Username already exists"}
            ) from exc

    async def list(self) -> Sequence[User]:
        return await self.users.list()

    async def update(self, user_id: UUID, data: UpdateUser) -> User:
        user = await self.users.by_id(user_id)
        if user is None:
            raise HTTPException(
                404, {"code": "USER_NOT_FOUND", "message": "User not found"}
            )
        for field, value in data.model_dump(exclude_none=True).items():
            setattr(user, field, value)
        await self.users.save()
        return user

    async def seed_admin(self) -> None:
        """Create the configured admin once without overwriting existing accounts."""
        if (
            not settings.jwt_secret
            or not settings.admin_username
            or not settings.admin_password
        ):
            raise RuntimeError(
                "Configure JWT_SECRET, ADMIN_USERNAME and ADMIN_PASSWORD"
            )
        if await self.users.by_name(settings.admin_username) is None:
            password_hash = await run_in_threadpool(
                hash_password, settings.admin_password
            )
            await self.users.seed(settings.admin_username, password_hash)
