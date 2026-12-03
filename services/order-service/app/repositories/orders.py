from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update

from app.models.domain import additions, items, orders, tables
from app.repositories.store import Row, Store


class OrderRepository(Store):
    async def table(self, key: UUID, lock: bool = False) -> Row | None:
        query = select(tables).where(tables.c.id == key)
        return await self.one(query.with_for_update() if lock else query)

    async def order(self, key: UUID, lock: bool = False) -> Row | None:
        query = select(orders).where(orders.c.id == key)
        return await self.one(query.with_for_update() if lock else query)

    async def counts_by_status(self) -> dict[str, int]:
        rows = await self.rows(
            select(orders.c.status, func.count().label("count")).group_by(
                orders.c.status
            )
        )
        return {row["status"]: row["count"] for row in rows}

    async def list_orders(
        self,
        status: str | None,
        table_id: UUID | None,
        table_session_id: UUID | None = None,
    ) -> list[Row]:
        query = select(orders).order_by(orders.c.created_at.desc(), orders.c.id)
        if status is not None:
            query = query.where(orders.c.status == status)
        if table_id is not None:
            query = query.where(orders.c.table_id == table_id)
        if table_session_id is not None:
            query = query.where(orders.c.table_session_id == table_session_id)
        return await self.rows(query)

    async def list_tables(self) -> list[Row]:
        return await self.rows(select(tables).order_by(tables.c.zone, tables.c.name))

    async def pending_changes(self, order_id: UUID) -> list[Row]:
        return await self.rows(
            select(additions).where(
                additions.c.order_id == order_id, additions.c.status == "PENDING"
            )
        )

    async def order_items(self, order_id: UUID) -> list[Row]:
        return await self.rows(
            select(items).where(items.c.order_id == order_id).order_by(items.c.id)
        )

    async def detail_changes(self, order_id: UUID) -> list[Row]:
        return await self.rows(
            select(additions.c.id, additions.c.status, additions.c.reason).where(
                additions.c.order_id == order_id
            )
        )

    async def set_status(self, order_id: UUID, status: str) -> None:
        await self.execute(
            update(orders)
            .where(orders.c.id == order_id)
            .values(status=status, updated_at=func.now())
        )

    async def reject_changes(self, order_id: UUID, reason: str) -> None:
        await self.execute(
            update(additions)
            .where(
                additions.c.order_id == order_id,
                additions.c.status == "PENDING",
            )
            .values(status="REJECTED", reason=reason)
        )

    async def occupy_table(self, table_id: UUID, status: str) -> None:
        await self.execute(
            update(tables).where(tables.c.id == table_id).values(status=status)
        )

    async def active_order_exists(
        self, table_id: UUID, excluded_order: UUID | None = None
    ) -> bool:
        query = select(orders.c.id).where(
            orders.c.table_id == table_id,
            orders.c.status.in_(("CONFIRMED", "PREPARING", "READY", "SERVED")),
        )
        if excluded_order is not None:
            query = query.where(orders.c.id != excluded_order)
        return await self.one(query.limit(1)) is not None

    async def expired(self, cutoff: datetime) -> list[Row]:
        return await self.rows(
            select(orders)
            .where(
                orders.c.status == "PENDING",
                orders.c.created_at <= cutoff,
            )
            .order_by(orders.c.created_at)
            .limit(50)
            .with_for_update(skip_locked=True)
        )
