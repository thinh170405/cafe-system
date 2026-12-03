from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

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
from app.schemas.domain import (
    Demand,
    IngredientData,
    RecipeData,
    RecipeView,
    StockCountData,
)

VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")


class Inventory:
    def __init__(self, repo: InventoryRepository) -> None:
        self.repo = repo

    async def list_ingredients(self, low: bool = False) -> list[Row]:
        return await self.repo.list_ingredients(low)

    async def movement_history(
        self,
        ingredient_id: UUID | None,
        kind: str | None,
        start: date | None,
        end: date | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Row], int]:
        from_time = datetime.combine(start, time.min, VIETNAM) if start else None
        to_time = (
            datetime.combine(end + timedelta(days=1), time.min, VIETNAM)
            if end
            else None
        )
        return await self.repo.movement_history(
            ingredient_id, kind, from_time, to_time, page, page_size
        )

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
            initial_stock = values["stock_quantity"]
            statement = ingredients.insert().values(
                id=uuid4(), **{**values, "stock_quantity": Decimal(0)}
            )
        else:
            old = await self.ingredient(key, True)
            target_stock = values.get("stock_quantity", old["stock_quantity"])
            if target_stock < old["reserved_quantity"]:
                raise failure(
                    409,
                    "STOCK_BELOW_RESERVED",
                    "Physical stock cannot be lower than the quantity held for orders",
                )
            movement = target_stock - old["stock_quantity"]
            if movement:
                await self.repo.move(key, movement, "adjust")
            statement = (
                update(ingredients).where(ingredients.c.id == key).values(**values)
            )
        try:
            row = await self.repo.one(statement.returning(ingredients))
            assert row is not None
            if key is None and initial_stock:
                row = await self.repo.move(row["id"], initial_stock, "adjust")
            return row
        except IntegrityError as exc:
            raise failure(
                409, "INGREDIENT_EXISTS", "Ingredient name already exists"
            ) from exc

    async def import_stock(self, key: UUID, quantity: Decimal) -> Row:
        await self.ingredient(key, True)
        return await self.repo.move(key, quantity, "import")

    async def count_stock(self, key: UUID, data: StockCountData, actor_id: UUID) -> Row:
        current = await self.ingredient(key, True)
        return await self.repo.record_count(
            key,
            current["stock_quantity"],
            data.actual_quantity,
            data.note,
            actor_id,
        )

    async def count_history(self, ingredient_id: UUID | None = None) -> list[Row]:
        return await self.repo.count_history(ingredient_id)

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
                "available": str(row["stock_quantity"] - row["reserved_quantity"]),
            }
            for row in stock
            if row["stock_quantity"] - row["reserved_quantity"] < required[row["id"]]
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
                    legacy_deducted=False,
                )
            )
        for row in stock:
            ingredient_id = row["id"]
            amount = required[ingredient_id]
            if existing is not None and existing["legacy_deducted"]:
                updated = await self.repo.move(
                    ingredient_id, -amount, "consume", demand.order_id
                )
            else:
                updated = await self.repo.hold(ingredient_id, amount)
            await self.repo.reserve_amount(reservation_id, ingredient_id, amount)
            available = updated["stock_quantity"] - updated["reserved_quantity"]
            if available <= updated["min_stock"]:
                await enqueue(
                    self.repo,
                    "stock.low",
                    {
                        "ingredient_id": str(ingredient_id),
                        "name": row["name"],
                        "stock_quantity": str(available),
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
            if reservation["legacy_deducted"]:
                await self.repo.move(
                    row["ingredient_id"], row["quantity"], "release", order_id
                )
            else:
                await self.repo.unhold(row["ingredient_id"], row["quantity"])
        await self.repo.execute(
            update(reservations)
            .where(
                reservations.c.id == reservation["id"],
            )
            .values(status="released")
        )

    async def consume(self, order_id: UUID) -> None:
        """Turn a new-style hold into physical usage when preparation begins."""
        await self.repo.lock(order_id)
        reservation = await self.repo.reservation(order_id)
        if reservation is None:
            raise RuntimeError("Preparing order has no stock reservation")
        if reservation["status"] != "reserved":
            return
        if not reservation["legacy_deducted"]:
            rows = await self.repo.reserved_rows(reservation["id"])
            await self.repo.lock_ingredients({row["ingredient_id"] for row in rows})
            for row in rows:
                await self.repo.move(
                    row["ingredient_id"], -row["quantity"], "consume", order_id
                )
                await self.repo.unhold(row["ingredient_id"], row["quantity"])
        await self.repo.execute(
            update(reservations)
            .where(reservations.c.id == reservation["id"])
            .values(status="committed")
        )


async def handle_order(store: Store, event: Event) -> None:
    service = Inventory(InventoryRepository(store.session))
    if event.event_type == "order.status_changed":
        if event.payload["new_status"] == "PREPARING":
            await service.consume(UUID(event.payload["order_id"]))
    elif event.event_type in {"order.cancelled", "order.rejected"}:
        await service.release(UUID(event.payload["order_id"]))
    else:
        await service.reserve(Demand.model_validate(event.payload))
