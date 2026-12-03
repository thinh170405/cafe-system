from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import jwt
from passlib.hash import bcrypt

from app.core.config import settings
from app.models.user import Role

TokenKind = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    return bcrypt.using(truncate_error=True).hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.verify(password, password_hash)


def issue_token(user_id: UUID, role: Role, kind: TokenKind, version: int = 0) -> str:
    """Sign an access or refresh token with its own expiration."""
    now = datetime.now(timezone.utc)
    lifetime = (
        timedelta(minutes=settings.access_token_minutes)
        if kind == "access"
        else timedelta(days=settings.refresh_token_days)
    )
    return jwt.encode(
        {
            "sub": str(user_id),
            "role": role.value,
            "iat": now,
            "exp": now + lifetime,
            "type": kind,
            "ver": version,
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_claims(token: str, kind: TokenKind) -> tuple[UUID, int]:
    """Validate signature, claims and purpose before using the subject."""
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "role", "iat", "exp", "type"]},
    )
    if claims["type"] != kind:
        raise jwt.InvalidTokenError("Invalid token purpose")
    Role(claims["role"])
    return UUID(claims["sub"]), int(claims.get("ver", 0))


def decode_token(token: str, kind: TokenKind) -> UUID:
    return decode_claims(token, kind)[0]
