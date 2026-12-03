from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.database import engine
from app.models.domain import orders, tables
from app.repositories.orders import OrderRepository
from app.schemas.domain import OrderInput
from app.services.orders import OrderService


@pytest.mark.integration
@pytest.mark.asyncio
async def test_table_bill_combines_orders_and_freezes_new_orders() -> None:
    test_engine = create_async_engine(engine.url)
    try:
        async with test_engine.connect() as conn:
            await conn.begin()
            async with AsyncSession(bind=conn) as session:
                table_id, actor = uuid4(), uuid4()
                await session.execute(
                    tables.insert().values(
                        id=table_id,
                        name=f"bill-{table_id}",
                        zone="test",
                        status="occupied",
                    )
                )
                await session.execute(
                    orders.insert().values(
                        [
                            {
                                "id": uuid4(),
                                "table_id": table_id,
                                "status": "SERVED",
                                "subtotal": 29000,
                                "created_by": actor,
                            },
                            {
                                "id": uuid4(),
                                "table_id": table_id,
                                "status": "SERVED",
                                "subtotal": 39000,
                                "created_by": actor,
                            },
                        ]
                    )
                )
                service = OrderService(OrderRepository(session))
                bill = await service.table_bill(table_id, True)
                assert len(bill.orders) == 2
                assert bill.total == Decimal(68000)
                assert bill.checkout_locked
                assert (
                    await session.execute(
                        select(tables.c.checkout_locked).where(tables.c.id == table_id)
                    )
                ).scalar_one()
                with pytest.raises(HTTPException) as exc:
                    await service.create(
                        OrderInput(
                            table_id=table_id,
                            items=[{"product_id": uuid4(), "quantity": 1}],
                        ),
                        actor,
                        "cashier",
                    )
                assert exc.value.detail["code"] == "TABLE_CHECKOUT"
            await conn.rollback()
    finally:
        await test_engine.dispose()
