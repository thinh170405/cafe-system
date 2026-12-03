from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.database import sessions
from app.repositories.inventory import InventoryRepository
from app.schemas.domain import Demand, IngredientData, RecipeData, StockCountData
from app.services.inventory import Inventory


@pytest.mark.integration
@pytest.mark.asyncio
async def test_hold_then_consume_or_release() -> None:
    async with sessions() as session:
        inventory = Inventory(InventoryRepository(session))
        ingredient = await inventory.save_ingredient(
            IngredientData(name=f"timing-{uuid4()}", unit="g", stock_quantity=100)
        )
        product_id = uuid4()
        await inventory.set_recipe(
            product_id,
            RecipeData(
                ingredients=[{"ingredient_id": ingredient["id"], "quantity": 25}]
            ),
        )

        cancelled = uuid4()
        await inventory.reserve(
            Demand(
                order_id=cancelled, items=[{"product_id": product_id, "quantity": 1}]
            )
        )
        held = await inventory.ingredient(ingredient["id"])
        assert held["stock_quantity"] == Decimal(100)
        assert held["reserved_quantity"] == Decimal(25)
        history, _ = await inventory.movement_history(
            ingredient["id"], "consume", None, None, 1, 20
        )
        assert history == []

        await inventory.release(cancelled)
        released = await inventory.ingredient(ingredient["id"])
        assert released["stock_quantity"] == Decimal(100)
        assert released["reserved_quantity"] == Decimal(0)

        prepared = uuid4()
        await inventory.reserve(
            Demand(order_id=prepared, items=[{"product_id": product_id, "quantity": 1}])
        )
        await inventory.consume(prepared)
        await inventory.consume(prepared)
        used = await inventory.ingredient(ingredient["id"])
        assert used["stock_quantity"] == Decimal(75)
        assert used["reserved_quantity"] == Decimal(0)
        history, count = await inventory.movement_history(
            ingredient["id"], "consume", None, None, 1, 20
        )
        assert count == 1
        assert history[0]["delta"] == Decimal(-25)

        actor_id = uuid4()
        count = await inventory.count_stock(
            ingredient["id"],
            StockCountData(actual_quantity=Decimal(70), note="Đổ vỡ khi pha chế"),
            actor_id,
        )
        assert count["expected_quantity"] == Decimal(75)
        assert count["actual_quantity"] == Decimal(70)
        assert count["variance"] == Decimal(-5)
        assert count["counted_by"] == actor_id
        assert (await inventory.ingredient(ingredient["id"]))["stock_quantity"] == 70
        assert (await inventory.count_history(ingredient["id"]))[0][
            "note"
        ] == "Đổ vỡ khi pha chế"
