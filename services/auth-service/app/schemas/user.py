from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user import Role


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_bcrypt_length(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Password exceeds bcrypt's 72-byte limit")
        return value


class CreateUser(Login):
    full_name: str = Field(min_length=1, max_length=200)
    role: Role


class UpdateUser(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class Refresh(BaseModel):
    refresh_token: str


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPair(AccessToken):
    refresh_token: str
