from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import engine
from app.repositories.menu import MenuRepository
from app.schemas.menu import CategoryInput, OptionInput, ProductInput
from app.services.menu import Menu


@pytest.mark.integration
@pytest.mark.asyncio
async def test_menu_edits_keep_existing_cart_option_ids() -> None:
    async with engine.connect() as connection:
        await connection.begin()
        async with AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            menu = Menu(MenuRepository(session))
            cat = await menu.save_category(CategoryInput(name=f"check-{uuid4()}"))
            small = OptionInput(type="size", name="S", extra_price=1)
            data = ProductInput(
                category_id=cat.id, name="Test", base_price=10, options=[small]
            )
            product = await menu.save_product(data)
            option_id = product.options[0].id
            changed = data.model_copy(
                update={
                    "name": "Test 2",
                    "options": [
                        OptionInput(type="topping", name="New", extra_price=2),
                        OptionInput(type="size", name="S", extra_price=3),
                    ],
                }
            )
            updated = await menu.save_product(changed, product.id)
            found = next(o for o in updated.options if o.name == "S")
            assert found.id == option_id
            assert found.extra_price == 3
        await connection.rollback()
