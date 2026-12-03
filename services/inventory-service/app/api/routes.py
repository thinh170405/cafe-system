from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.access import actor, require_roles
from app.core.database import sessions
from app.repositories.inventory import InventoryRepository
from app.schemas.domain import (
    IngredientData,
    IngredientUpdate,
    IngredientView,
    MovementHistory,
    MovementKind,
    MovementView,
    RecipeData,
    RecipeView,
    StockImport,
    StockCountData,
    StockCountView,
)
from app.services.inventory import Inventory

router = APIRouter(prefix="/inventory")
admin = Depends(require_roles("admin", "manager"))
cashier = Depends(require_roles("admin", "cashier", "manager"))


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


@router.post("/ingredients/{ingredient_id}/count", dependencies=[admin])
async def count_stock(
    ingredient_id: UUID,
    data: StockCountData,
    service: InventoryDep,
    actor_id: Annotated[UUID, Depends(actor)],
) -> StockCountView:
    row = await service.count_stock(ingredient_id, data, actor_id)
    ingredient = await service.ingredient(ingredient_id)
    return StockCountView.model_validate(
        {**row, "ingredient_name": ingredient["name"], "unit": ingredient["unit"]}
    )


@router.get("/counts", dependencies=[admin])
async def count_history(
    service: InventoryDep, ingredient_id: UUID | None = None
) -> list[StockCountView]:
    return [
        StockCountView.model_validate(row)
        for row in await service.count_history(ingredient_id)
    ]


@router.get("/movements", response_model=MovementHistory, dependencies=[admin])
async def movement_history(
    service: InventoryDep,
    ingredient_id: UUID | None = None,
    type: MovementKind | None = None,
    start: date | None = None,
    end: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> MovementHistory:
    if start and end and start > end:
        raise HTTPException(422, "start must be on or before end")
    rows, total = await service.movement_history(
        ingredient_id, type, start, end, page, page_size
    )
    return MovementHistory(
        items=[MovementView.model_validate(row) for row in rows],
        total_count=total,
        page=page,
        page_size=page_size,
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
