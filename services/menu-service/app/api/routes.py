from collections.abc import Callable, Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.models.menu import Category, Product
from app.repositories.menu import MenuRepository
from app.schemas.menu import (
    Availability,
    CategoryInput,
    CategoryView,
    ProductInput,
    ProductView,
)
from app.services.menu import Menu


def require_roles(*roles: str) -> Callable[..., None]:
    """Authorize the role supplied by the internal gateway."""

    def check(role: Annotated[str | None, Header(alias="X-User-Role")] = None) -> None:
        if role is None:
            raise HTTPException(
                401, {"code": "UNAUTHORIZED", "message": "Authentication required"}
            )
        if role not in roles:
            raise HTTPException(
                403, {"code": "FORBIDDEN", "message": "Role not permitted"}
            )

    return check


def get_menu(session: Annotated[AsyncSession, Depends(get_session)]) -> Menu:
    return Menu(MenuRepository(session))


MenuDep = Annotated[Menu, Depends(get_menu)]
admin = Depends(require_roles("admin", "manager"))
cashier = Depends(require_roles("admin", "cashier", "manager"))
router = APIRouter(
    prefix="/menu",
    dependencies=[
        Depends(require_roles("admin", "manager", "cashier", "waiter", "barista"))
    ],
)
guest_router = APIRouter()


@guest_router.get("/guest/menu/products", response_model=list[ProductView])
async def guest_products(menu: MenuDep) -> list[ProductView]:
    return await menu.products(None, True)


@guest_router.get("/guest/menu/categories", response_model=list[CategoryView])
async def guest_categories(menu: MenuDep) -> Sequence[Category]:
    return await menu.categories()


@router.get("/categories", response_model=list[CategoryView])
async def list_categories(menu: MenuDep) -> Sequence[Category]:
    return await menu.categories()


@router.get("/categories/{key}", response_model=CategoryView)
async def get_category(key: UUID, menu: MenuDep) -> Category:
    return await menu.category(key)


@router.post(
    "/categories", response_model=CategoryView, status_code=201, dependencies=[admin]
)
async def create_category(data: CategoryInput, menu: MenuDep) -> Category:
    return await menu.save_category(data)


@router.put("/categories/{key}", response_model=CategoryView, dependencies=[admin])
async def update_category(key: UUID, data: CategoryInput, menu: MenuDep) -> Category:
    return await menu.save_category(data, key)


@router.delete("/categories/{key}", status_code=204, dependencies=[admin])
async def delete_category(key: UUID, menu: MenuDep) -> None:
    await menu.delete_category(key)


@router.get("/products")
async def list_products(
    menu: MenuDep, category_id: UUID | None = None, available: bool | None = None
) -> list[ProductView]:
    return await menu.products(category_id, available)


@router.get("/products/{key}", response_model=ProductView)
async def get_product(key: UUID, menu: MenuDep) -> Product:
    return await menu.product(key)


@router.post(
    "/products", response_model=ProductView, status_code=201, dependencies=[admin]
)
async def create_product(data: ProductInput, menu: MenuDep) -> Product:
    return await menu.save_product(data)


@router.put("/products/{key}", response_model=ProductView, dependencies=[admin])
async def update_product(key: UUID, data: ProductInput, menu: MenuDep) -> Product:
    return await menu.save_product(data, key)


@router.delete("/products/{key}", status_code=204, dependencies=[admin])
async def delete_product(key: UUID, menu: MenuDep) -> None:
    await menu.delete_product(key)


@router.patch(
    "/products/{key}/availability", response_model=ProductView, dependencies=[cashier]
)
async def availability(key: UUID, data: Availability, menu: MenuDep) -> Product:
    return await menu.availability(key, data.is_available)
