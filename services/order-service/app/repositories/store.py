from collections.abc import Mapping
from typing import Any

from sqlalchemy import Executable, Result
from sqlalchemy.ext.asyncio import AsyncSession


Row = Mapping[str, Any]


class Store:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def execute(self, statement: Executable) -> Result[Any]:
        return await self.session.execute(statement)

    async def one(self, statement: Executable) -> Row | None:
        return (await self.execute(statement)).mappings().one_or_none()

    async def rows(self, statement: Executable) -> list[Row]:
        return list((await self.execute(statement)).mappings())
