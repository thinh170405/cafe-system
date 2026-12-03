from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.database import sessions
from app.repositories.inventory import InventoryRepository
from app.schemas.domain import IngredientData, IngredientUpdate
from app.services.inventory import Inventory


@pytest.mark.integration
@pytest.mark.asyncio
async def test_edit_threshold_preserves_intervening_stock_import() -> None:
    async with sessions() as session:
        stock = Inventory(InventoryRepository(session))
        name = f"check-{uuid4()}"
        row = await stock.save_ingredient(
            IngredientData(name=name, unit="g", stock_quantity=5)
        )
        await stock.import_stock(row["id"], Decimal("1.25"))
        metadata = IngredientUpdate(id=row["id"], name=name, unit="g", min_stock=9)
        updated = await stock.save_ingredient(metadata, row["id"])
        assert updated["stock_quantity"] == Decimal("6.25")
        assert updated["min_stock"] == 9
        counted = metadata.model_copy(update={"stock_quantity": Decimal("0")})
        zeroed = await stock.save_ingredient(counted, row["id"])
        assert zeroed["stock_quantity"] == 0
        history, total = await stock.movement_history(
            row["id"], None, None, None, 1, 20
        )
        assert total == 3
        assert {(entry["type"], entry["delta"]) for entry in history} == {
            ("adjust", Decimal("5")),
            ("import", Decimal("1.25")),
            ("adjust", Decimal("-6.25")),
        }
        imports, count = await stock.movement_history(
            row["id"], "import", None, None, 1, 1
        )
        assert count == 1 and len(imports) == 1
