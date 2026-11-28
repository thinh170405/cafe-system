from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Role, User


class Users:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def by_name(self, username: str) -> User | None:
        return await self.session.scalar(select(User).where(User.username == username))

    async def by_id(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def list(self) -> Sequence[User]:
        return (await self.session.scalars(select(User).order_by(User.username))).all()

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.commit()
        return user

    async def save(self) -> None:
        await self.session.commit()

    async def seed(self, username: str, password_hash: str) -> None:
        await self.session.execute(
            insert(User)
            .values(
                username=username,
                password_hash=password_hash,
                full_name="Administrator",
                role=Role.admin,
            )
            .on_conflict_do_nothing(index_elements=[User.username])
        )
        await self.session.commit()
