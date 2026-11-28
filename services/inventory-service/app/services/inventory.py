from collections import defaultdict
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.core.access import failure
from app.core.http import correlation_id
from app.events.worker import Event, enqueue
from app.models.domain import (
    deferred_changes,
    ingredients,
    processed_changes,
    reservations,
    terminal_orders,
)
from app.repositories.inventory import InventoryRepository
from app.repositories.store import Row, Store
from app.schemas.domain import Demand, IngredientData, RecipeData, RecipeView


class Inventory:
    def __init__(self, repo: InventoryRepository) -> None:
        self.repo = repo

    async def list_ingredients(self, low: bool = False) -> list[Row]:
        return await self.repo.list_ingredients(low)

    async def ingredient(self, key: UUID, lock: bool = False) -> Row:
        row = await self.repo.ingredient(key, lock)
        if row is None:
            raise failure(404, "INGREDIENT_NOT_FOUND", "Ingredient not found")
        return row

    async def save_ingredient(
        self, data: IngredientData, key: UUID | None = None
    ) -> Row:
        values = data.model_dump(exclude={"id"}, exclude_unset=key is not None)
        if key is None:
            statement = ingredients.insert().values(id=uuid4(), **values)
        else:
            old = await self.ingredient(key, True)
            movement = (
                values.get("stock_quantity", old["stock_quantity"])
                - old["stock_quantity"]
            )
            if movement:
                await self.repo.move(key, movement, "adjust")
            statement = (
                update(ingredients).where(ingredients.c.id == key).values(**values)
            )
        try:
            row = await self.repo.one(statement.returning(ingredients))
            assert row is not None
            return row
        except IntegrityError as exc:
            raise failure(
                409, "INGREDIENT_EXISTS", "Ingredient name already exists"
            ) from exc

    async def import_stock(self, key: UUID, quantity: Decimal) -> Row:
        await self.ingredient(key, True)
        return await self.repo.move(key, quantity, "import")

    async def recipe(self, key: UUID) -> RecipeView:
        rows = await self.repo.products_recipes({key})
        return RecipeView.model_validate({"product_id": key, "ingredients": rows})

    async def set_recipe(self, key: UUID, data: RecipeData) -> RecipeView:
        for line in data.ingredients:
            await self.ingredient(line.ingredient_id)
        await self.repo.replace_recipe(
            key, [line.model_dump() for line in data.ingredients]
        )
        return await self.recipe(key)

    async def reservations_closed(self, order_id: UUID) -> bool:
        return (
            await self.repo.one(
                select(terminal_orders).where(terminal_orders.c.order_id == order_id)
            )
            is not None
        )

    async def reserve(self, demand: Demand) -> None:
        """Check all demand under row locks, then reserve everything or leave stock untouched."""
        await self.repo.lock(demand.order_id)
        if await self.reservations_closed(demand.order_id):
            return
        existing = await self.repo.reservation(demand.order_id)
        payload = {"order_id": str(demand.order_id)}
        if demand.change_id is not None:
            if existing is None:
                await self.repo.execute(
                    insert(deferred_changes)
                    .values(
                        change_id=demand.change_id,
                        order_id=demand.order_id,
                        demand=demand.model_dump(mode="json"),
                        correlation_id=correlation_id.get(),
                    )
                    .on_conflict_do_nothing()
                )
                return
            change = await self.repo.one(
                insert(processed_changes)
                .values(change_id=demand.change_id)
                .on_conflict_do_nothing()
                .returning(processed_changes.c.change_id)
            )
            if change is None:
                return
            payload["change_id"] = str(demand.change_id)
        elif existing is not None:
            return

        ordered: dict[UUID, int] = defaultdict(int)
        for line in demand.items:
            ordered[line.product_id] += line.quantity
        rows = await self.repo.products_recipes(set(ordered))
        if ordered.keys() - {row["product_id"] for row in rows}:
            await enqueue(
                self.repo,
                "inventory.failed",
                {**payload, "reason": "RECIPE_NOT_FOUND", "missing": []},
            )
            return

        required: dict[UUID, Decimal] = defaultdict(Decimal)
        for row in rows:
            required[row["ingredient_id"]] += (
                row["quantity"] * ordered[row["product_id"]]
            )
        stock = await self.repo.lock_ingredients(set(required))
        missing = [
            {
                "ingredient_id": str(row["id"]),
                "name": row["name"],
                "required": str(required[row["id"]]),
                "available": str(row["stock_quantity"]),
            }
            for row in stock
            if row["stock_quantity"] < required[row["id"]]
        ]
        if missing:
            await enqueue(
                self.repo,
                "inventory.failed",
                {**payload, "reason": "INSUFFICIENT_STOCK", "missing": missing},
            )
            return

        reservation_id = existing["id"] if existing is not None else uuid4()
        if existing is None:
            await self.repo.execute(
                reservations.insert().values(
                    id=reservation_id,
                    order_id=demand.order_id,
                    status="reserved",
                )
            )
        for row in stock:
            ingredient_id = row["id"]
            amount = required[ingredient_id]
            updated = await self.repo.move(
                ingredient_id, -amount, "consume", demand.order_id
            )
            await self.repo.reserve_amount(reservation_id, ingredient_id, amount)
            if updated["stock_quantity"] <= updated["min_stock"]:
                await enqueue(
                    self.repo,
                    "stock.low",
                    {
                        "ingredient_id": str(ingredient_id),
                        "name": row["name"],
                        "stock_quantity": str(updated["stock_quantity"]),
                        "min_stock": str(updated["min_stock"]),
                    },
                )
        await enqueue(self.repo, "inventory.reserved", payload)
        if demand.change_id is None:
            await self.finish_deferred(demand.order_id)

    async def finish_deferred(self, order_id: UUID) -> None:
        """Process item changes that arrived before the initial order event."""
        rows = await self.repo.rows(
            select(deferred_changes).where(deferred_changes.c.order_id == order_id)
        )
        for row in rows:
            token = correlation_id.set(row["correlation_id"])
            try:
                await self.reserve(Demand.model_validate(row["demand"]))
            finally:
                correlation_id.reset(token)
        await self.clear_deferred(order_id)

    async def clear_deferred(self, order_id: UUID) -> None:
        await self.repo.execute(
            delete(deferred_changes).where(deferred_changes.c.order_id == order_id)
        )

    async def release(self, order_id: UUID) -> None:
        """Close the reservation even if the initial order event has yet to arrive."""
        await self.repo.lock(order_id)
        await self.repo.execute(
            insert(terminal_orders).values(order_id=order_id).on_conflict_do_nothing()
        )
        await self.clear_deferred(order_id)
        reservation = await self.repo.reservation(order_id)
        if reservation is None or reservation["status"] != "reserved":
            return
        rows = await self.repo.reserved_rows(reservation["id"])
        await self.repo.lock_ingredients({row["ingredient_id"] for row in rows})
        for row in rows:
            await self.repo.move(
                row["ingredient_id"], row["quantity"], "release", order_id
            )
        await self.repo.execute(
            update(reservations)
            .where(
                reservations.c.id == reservation["id"],
            )
            .values(status="released")
        )


async def handle_order(store: Store, event: Event) -> None:
    service = Inventory(InventoryRepository(store.session))
    if event.event_type in {"order.cancelled", "order.rejected"}:
        await service.release(UUID(event.payload["order_id"]))
    else:
        await service.reserve(Demand.model_validate(event.payload))
