from collections import defaultdict, deque
from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException
from pydantic import TypeAdapter
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from app.core.cache import generation, invalidate, redis
from app.core.http import logger
from app.events.publisher import ProductUpdated, publish_update
from app.models.menu import Category, Product, ProductOption
from app.repositories.menu import MenuRepository
from app.schemas.menu import CategoryInput, ProductInput, ProductView

products_adapter = TypeAdapter(list[ProductView])


class Menu:
    def __init__(self, repo: MenuRepository) -> None:
        self.repo = repo

    async def categories(self) -> Sequence[Category]:
        return await self.repo.categories()

    async def category(self, key: UUID) -> Category:
        result = await self.repo.category(key)
        if result is None:
            raise HTTPException(
                404, {"code": "CATEGORY_NOT_FOUND", "message": "Category not found"}
            )
        return result

    async def save_category(
        self, data: CategoryInput, key: UUID | None = None
    ) -> Category:
        if key is None:
            category = Category(**data.model_dump())
            self.repo.add(category)
        else:
            category = await self.category(key)
            category.name = data.name
            category.sort_order = data.sort_order
        await self.save()
        return category

    async def delete_category(self, key: UUID) -> None:
        await self.repo.delete(await self.category(key))
        await self.save()

    async def product(self, key: UUID, lock: bool = False) -> Product:
        result = await self.repo.product(key, lock)
        if result is None:
            raise HTTPException(
                404, {"code": "PRODUCT_NOT_FOUND", "message": "Product not found"}
            )
        return result

    async def products(
        self, category_id: UUID | None, available: bool | None
    ) -> list[ProductView]:
        """Cache each filter combination for 60 seconds."""
        key = None
        try:
            key = f"menu:products:{await generation()}:{category_id}:{available}"
            cached = await redis.get(key)
            if cached is not None:
                return products_adapter.validate_json(cached)
        except RedisError:
            logger.warning("Redis read failed")
        result = [
            ProductView.model_validate(row)
            for row in await self.repo.products(category_id, available)
        ]
        if key is not None:
            try:
                await redis.set(key, products_adapter.dump_json(result), ex=60)
            except RedisError:
                logger.warning("Redis write failed")
        return result

    async def save(self) -> None:
        try:
            await self.repo.save()
        except IntegrityError as exc:
            raise HTTPException(
                409,
                {
                    "code": "MENU_CONFLICT",
                    "message": "Menu data conflicts with existing records",
                },
            ) from exc
        try:
            await invalidate()
        except RedisError:
            logger.warning("Redis invalidation failed")

    async def save_product(
        self, data: ProductInput, key: UUID | None = None
    ) -> Product:
        await self.category(data.category_id)
        values = data.model_dump(exclude={"options"})
        if key is None:
            options = [ProductOption(**option.model_dump()) for option in data.options]
            product = Product(**values, options=options)
            self.repo.add(product)
            changed = False
        else:
            product = await self.product(key, lock=True)
            changed = (
                product.base_price != data.base_price
                or product.is_available != data.is_available
            )
            for name, value in values.items():
                setattr(product, name, value)
            # Open order drafts reference option IDs even when a price changes.
            existing: dict[tuple[str, str], deque[ProductOption]] = defaultdict(deque)
            for option in product.options:
                existing[option.type, option.name].append(option)
            options = []
            for entry in data.options:
                matches = existing[entry.type, entry.name]
                if matches:
                    option = matches.popleft()
                    option.extra_price = entry.extra_price
                else:
                    option = ProductOption(**entry.model_dump())
                options.append(option)
            product.options = options
        await self.save()
        if changed:
            await self.publish(product)
        return product

    async def availability(self, key: UUID, available: bool) -> Product:
        product = await self.product(key, lock=True)
        changed = product.is_available != available
        product.is_available = available
        await self.save()
        if changed:
            await self.publish(product)
        return product

    async def delete_product(self, key: UUID) -> None:
        await self.repo.delete(await self.product(key, lock=True))
        await self.save()

    async def publish(self, product: Product) -> None:
        try:
            await publish_update(
                ProductUpdated(
                    product_id=product.id,
                    is_available=product.is_available,
                    base_price=product.base_price,
                )
            )
        except Exception:
            logger.exception("Failed to publish product.updated for %s", product.id)
