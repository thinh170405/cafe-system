from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header

from app.core.access import actor, all_roles, require_roles
from app.core.database import sessions
from app.repositories.orders import OrderRepository
from app.schemas.domain import (
    ChangeView,
    ItemsInput,
    OrderInput,
    OrderStatus,
    OrderSummary,
    OrderView,
    StatusInput,
    TableData,
    TablePatch,
    TableView,
)
from app.services.orders import OrderService

router = APIRouter(dependencies=[Depends(require_roles(*all_roles))])
admin = Depends(require_roles("admin"))
server = Depends(require_roles("waiter", "cashier"))
cashier = Depends(require_roles("cashier", "admin"))
Actor = Annotated[UUID, Depends(actor)]
Role = Annotated[str, Header(alias="X-User-Role")]


async def get_service() -> AsyncIterator[OrderService]:
    async with sessions.begin() as session:
        yield OrderService(OrderRepository(session))


Orders = Annotated[OrderService, Depends(get_service)]


@router.get("/tables")
async def tables(service: Orders) -> list[TableView]:
    return [TableView.model_validate(row) for row in await service.list_tables()]


@router.post("/tables", status_code=201, dependencies=[admin])
async def create_table(data: TableData, service: Orders) -> TableView:
    return TableView.model_validate(await service.save_table(data))


@router.patch("/tables/{table_id}", dependencies=[admin])
async def edit_table(table_id: UUID, data: TablePatch, service: Orders) -> TableView:
    return TableView.model_validate(await service.save_table(data, table_id))


@router.get("/orders")
async def orders(
    service: Orders, status: OrderStatus | None = None, table_id: UUID | None = None
) -> list[OrderSummary]:
    return [
        OrderSummary.model_validate(row)
        for row in await service.list_orders(status, table_id)
    ]


@router.post("/orders", status_code=201, dependencies=[server])
async def create(
    data: OrderInput, service: Orders, user_id: Actor, role: Role
) -> OrderView:
    return await service.create(data, user_id, role)


@router.get("/orders/{order_id}")
async def detail(order_id: UUID, service: Orders) -> OrderView:
    return await service.detail(order_id)


@router.post("/orders/{order_id}/items", status_code=202, dependencies=[server])
async def add_items(
    order_id: UUID, data: ItemsInput, service: Orders, user_id: Actor, role: Role
) -> ChangeView:
    return await service.add_items(order_id, data.items, user_id, role)


@router.patch("/orders/{order_id}/status")
async def change_status(
    order_id: UUID, data: StatusInput, service: Orders, role: Role
) -> OrderView:
    return await service.transition(order_id, data.status, role)


@router.post("/orders/{order_id}/cancel", dependencies=[cashier])
async def cancel(order_id: UUID, service: Orders) -> OrderView:
    return await service.cancel(order_id)
