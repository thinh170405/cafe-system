from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, bindparam, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.domain import (
    ingredients,
    movements,
    recipes,
    reservation_items,
    reservations,
    stock_counts,
)
from app.repositories.store import Row, Store


class InventoryRepository(Store):
    async def lock(self, key: UUID) -> None:
        """Serialize operations on one logical entity, including rows not yet present."""
        value = int.from_bytes(key.bytes[:8], byteorder="big", signed=True)
        await self.execute(
            select(
                func.pg_advisory_xact_lock(
                    bindparam("lock_key", value, type_=BigInteger)
                )
            )
        )

    async def ingredient(self, key: UUID, lock: bool = False) -> Row | None:
        query = select(ingredients).where(ingredients.c.id == key)
        return await self.one(query.with_for_update() if lock else query)

    async def list_ingredients(self, low: bool = False) -> list[Row]:
        query = select(ingredients).order_by(ingredients.c.name)
        if low:
            query = query.where(
                ingredients.c.stock_quantity - ingredients.c.reserved_quantity
                <= ingredients.c.min_stock
            )
        return await self.rows(query)

    async def hold(self, ingredient_id: UUID, quantity: Decimal) -> Row:
        row = await self.one(
            update(ingredients)
            .where(ingredients.c.id == ingredient_id)
            .values(reserved_quantity=ingredients.c.reserved_quantity + quantity)
            .returning(ingredients)
        )
        assert row is not None
        return row

    async def unhold(self, ingredient_id: UUID, quantity: Decimal) -> Row:
        row = await self.one(
            update(ingredients)
            .where(ingredients.c.id == ingredient_id)
            .values(reserved_quantity=ingredients.c.reserved_quantity - quantity)
            .returning(ingredients)
        )
        assert row is not None
        return row

    async def movement_history(
        self,
        ingredient_id: UUID | None,
        kind: str | None,
        start,
        end,
        page: int,
        page_size: int,
    ) -> tuple[list[Row], int]:
        source = movements.join(
            ingredients, movements.c.ingredient_id == ingredients.c.id
        )
        conditions = []
        if ingredient_id is not None:
            conditions.append(movements.c.ingredient_id == ingredient_id)
        if kind is not None:
            conditions.append(movements.c.type == kind)
        if start is not None:
            conditions.append(movements.c.created_at >= start)
        if end is not None:
            conditions.append(movements.c.created_at < end)
        total = await self.one(
            select(func.count().label("total")).select_from(source).where(*conditions)
        )
        rows = await self.rows(
            select(
                movements.c.id,
                movements.c.ingredient_id,
                ingredients.c.name.label("ingredient_name"),
                ingredients.c.unit,
                movements.c.type,
                movements.c.quantity,
                movements.c.delta,
                movements.c.ref,
                movements.c.created_at,
            )
            .select_from(source)
            .where(*conditions)
            .order_by(movements.c.created_at.desc(), movements.c.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return rows, total["total"] if total else 0

    async def record_count(
        self,
        ingredient_id: UUID,
        expected: Decimal,
        actual: Decimal,
        note: str | None,
        actor_id: UUID,
    ) -> Row:
        count_id = uuid4()
        if actual != expected:
            await self.move(ingredient_id, actual - expected, "adjust", count_id)
        row = await self.one(
            stock_counts.insert()
            .values(
                id=count_id,
                ingredient_id=ingredient_id,
                expected_quantity=expected,
                actual_quantity=actual,
                variance=actual - expected,
                note=note,
                counted_by=actor_id,
            )
            .returning(stock_counts)
        )
        assert row is not None
        return row

    async def count_history(self, ingredient_id: UUID | None = None) -> list[Row]:
        query = (
            select(
                stock_counts,
                ingredients.c.name.label("ingredient_name"),
                ingredients.c.unit,
            )
            .join(ingredients, stock_counts.c.ingredient_id == ingredients.c.id)
            .order_by(stock_counts.c.created_at.desc(), stock_counts.c.id.desc())
            .limit(100)
        )
        if ingredient_id is not None:
            query = query.where(stock_counts.c.ingredient_id == ingredient_id)
        return await self.rows(query)

    async def products_recipes(self, product_ids: set[UUID]) -> list[Row]:
        return await self.rows(
            select(recipes)
            .where(recipes.c.product_id.in_(product_ids))
            .order_by(recipes.c.ingredient_id)
        )

    async def replace_recipe(self, product_id: UUID, rows: list[dict]) -> None:
        await self.lock(product_id)
        await self.execute(delete(recipes).where(recipes.c.product_id == product_id))
        if rows:
            await self.execute(
                recipes.insert().values(
                    [{"id": uuid4(), "product_id": product_id, **row} for row in rows]
                )
            )

    async def lock_ingredients(self, keys: set[UUID]) -> list[Row]:
        return await self.rows(
            select(ingredients)
            .where(ingredients.c.id.in_(keys))
            .order_by(ingredients.c.id)
            .with_for_update()
        )

    async def reservation(self, order_id: UUID) -> Row | None:
        return await self.one(
            select(reservations).where(reservations.c.order_id == order_id)
        )

    async def reserved_rows(self, reservation_id: UUID) -> list[Row]:
        return await self.rows(
            select(reservation_items).where(
                reservation_items.c.reservation_id == reservation_id
            )
        )

    async def move(
        self, ingredient_id: UUID, delta: Decimal, kind: str, ref: UUID | None = None
    ):
        row = await self.one(
            update(ingredients)
            .where(ingredients.c.id == ingredient_id)
            .values(stock_quantity=ingredients.c.stock_quantity + delta)
            .returning(ingredients)
        )
        await self.execute(
            movements.insert().values(
                id=uuid4(),
                ingredient_id=ingredient_id,
                type=kind,
                quantity=abs(delta),
                delta=delta,
                ref=ref,
            )
        )
        assert row is not None
        return row

    async def reserve_amount(
        self, reservation_id: UUID, ingredient_id: UUID, amount: Decimal
    ) -> None:
        await self.execute(
            insert(reservation_items)
            .values(
                reservation_id=reservation_id,
                ingredient_id=ingredient_id,
                quantity=amount,
            )
            .on_conflict_do_update(
                index_elements=[
                    reservation_items.c.reservation_id,
                    reservation_items.c.ingredient_id,
                ],
                set_={"quantity": reservation_items.c.quantity + amount},
            )
        )
