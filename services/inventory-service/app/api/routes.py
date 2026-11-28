from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.access import require_roles
from app.core.database import sessions
from app.repositories.inventory import InventoryRepository
from app.schemas.domain import (
    IngredientData,
    IngredientUpdate,
    IngredientView,
    RecipeData,
    RecipeView,
    StockImport,
)
from app.services.inventory import Inventory

router = APIRouter(prefix="/inventory")
admin = Depends(require_roles("admin"))
cashier = Depends(require_roles("admin", "cashier"))


async def get_inventory() -> AsyncIterator[Inventory]:
    async with sessions.begin() as session:
        yield Inventory(InventoryRepository(session))


InventoryDep = Annotated[Inventory, Depends(get_inventory)]


@router.get("/ingredients", dependencies=[admin])
async def ingredients(service: InventoryDep) -> list[IngredientView]:
    return [
        IngredientView.model_validate(row) for row in await service.list_ingredients()
    ]


@router.post("/ingredients", status_code=201, dependencies=[admin])
async def add_ingredient(data: IngredientData, service: InventoryDep) -> IngredientView:
    return IngredientView.model_validate(await service.save_ingredient(data))


@router.put("/ingredients", dependencies=[admin])
async def edit_ingredient(
    data: IngredientUpdate, service: InventoryDep
) -> IngredientView:
    return IngredientView.model_validate(await service.save_ingredient(data, data.id))


@router.post("/ingredients/{ingredient_id}/import", dependencies=[admin])
async def import_stock(
    ingredient_id: UUID, data: StockImport, service: InventoryDep
) -> IngredientView:
    return IngredientView.model_validate(
        await service.import_stock(ingredient_id, data.quantity)
    )


@router.get("/recipes/{product_id}", dependencies=[admin])
async def recipe(product_id: UUID, service: InventoryDep) -> RecipeView:
    return await service.recipe(product_id)


@router.put("/recipes/{product_id}", dependencies=[admin])
async def set_recipe(
    product_id: UUID, data: RecipeData, service: InventoryDep
) -> RecipeView:
    return await service.set_recipe(product_id, data)


@router.get("/low-stock", dependencies=[cashier])
async def low_stock(service: InventoryDep) -> list[IngredientView]:
    return [
        IngredientView.model_validate(row)
        for row in await service.list_ingredients(low=True)
    ]
