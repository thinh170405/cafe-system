from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.menu import Category, Product


class MenuRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def categories(self) -> Sequence[Category]:
        query = select(Category).order_by(Category.sort_order, Category.name)
        return (await self.session.scalars(query)).all()

    async def category(self, key: UUID) -> Category | None:
        return await self.session.get(Category, key)

    async def product(self, key: UUID, lock: bool = False) -> Product | None:
        return await self.session.get(Product, key, with_for_update=lock)

    async def products(
        self, category_id: UUID | None, available: bool | None
    ) -> Sequence[Product]:
        query = select(Product).order_by(Product.created_at, Product.id)
        if category_id is not None:
            query = query.where(Product.category_id == category_id)
        if available is not None:
            query = query.where(Product.is_available == available)
        return (await self.session.scalars(query)).all()

    def add(self, model: Category | Product) -> None:
        self.session.add(model)

    async def delete(self, model: Category | Product) -> None:
        await self.session.delete(model)

    async def save(self) -> None:
        await self.session.commit()
