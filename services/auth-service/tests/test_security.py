from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest

from app.core.config import settings
from app.core.security import decode_token, hash_password, issue_token, verify_password
from app.models.user import Role


@pytest.fixture(autouse=True)
def jwt_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "jwt_secret", "unit-test-key-for-hs256-signing-only")


def test_password() -> None:
    hashed = hash_password("example")
    assert verify_password("example", hashed)
    assert not verify_password("wrong", hashed)


def test_token_purpose() -> None:
    user = uuid4()
    token = issue_token(user, Role.admin, "access")
    assert decode_token(token, "access") == user
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token, "refresh")


def test_expired_token() -> None:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "role": "admin",
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(token, "access")
