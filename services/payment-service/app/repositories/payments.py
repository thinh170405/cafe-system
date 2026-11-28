from datetime import date
from uuid import UUID, uuid4
from sqlalchemy import Date, case, cast, func, select, true, update
from sqlalchemy.dialects.postgresql import insert
from app.models.domain import invoices, payments, snapshots
from app.repositories.store import Row, Store
from app.schemas.payments import CreatePayment, HistoryEntry, PaymentHistory, Snapshot

RANK = {
    "PENDING": 0,
    "CONFIRMED": 1,
    "PREPARING": 2,
    "READY": 3,
    "SERVED": 4,
    "PAID": 5,
    "REJECTED": 5,
    "CANCELLED": 5,
}


class PaymentRepository(Store):
    async def history(
        self, paid_by: UUID | None, day: date | None, page: int, page_size: int
    ) -> PaymentHistory:
        """Read a page and its full-period totals from the same database snapshot."""
        recorded_at = func.coalesce(invoices.c.issued_at, payments.c.created_at)
        query = select(
            payments.c.id,
            payments.c.order_id,
            payments.c.method,
            payments.c.provider,
            payments.c.status,
            payments.c.amount,
            payments.c.paid_by,
            payments.c.created_at,
            recorded_at.label("recorded_at"),
        ).select_from(
            payments.outerjoin(invoices, invoices.c.payment_id == payments.c.id)
        )
        if paid_by is not None:
            query = query.where(payments.c.paid_by == paid_by)
        if day is not None:
            local_time = func.timezone("Asia/Ho_Chi_Minh", recorded_at)
            query = query.where(cast(local_time, Date) == day)
        ledger = query.cte("ledger")
        completed = ledger.c.status == "completed"
        received = func.sum(ledger.c.amount)
        totals = (
            select(
                func.count().label("total_count"),
                func.coalesce(
                    received.filter(completed, ledger.c.method == "cash"), 0
                ).label("cash_received"),
                func.coalesce(
                    received.filter(completed, ledger.c.method == "qr"), 0
                ).label("qr_received"),
            )
            .select_from(ledger)
            .subquery()
        )
        entries = (
            select(ledger)
            .order_by(ledger.c.recorded_at.desc(), ledger.c.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .subquery()
        )
        rows = await self.rows(
            select(totals, entries)
            .select_from(totals.outerjoin(entries, true()))
            .order_by(entries.c.recorded_at.desc(), entries.c.id.desc())
        )
        summary = rows[0]
        return PaymentHistory(
            items=[
                HistoryEntry.model_validate(row)
                for row in rows
                if row["id"] is not None
            ],
            total_count=summary["total_count"],
            cash_received=summary["cash_received"],
            qr_received=summary["qr_received"],
            total_received=summary["cash_received"] + summary["qr_received"],
        )

    async def project(self, data: Snapshot) -> None:
        """Apply only forward transitions when RabbitMQ redelivers old snapshots."""
        values = {
            "status": data.new_status,
            "total": data.total,
            "items_json": data.items,
        }
        await self.execute(
            insert(snapshots)
            .values(order_id=data.order_id, **values)
            .on_conflict_do_update(
                index_elements=[snapshots.c.order_id],
                set_=values,
                where=case(RANK, value=snapshots.c.status, else_=-1)
                < RANK[data.new_status],
            )
        )

    async def lock_key(self, key: str) -> None:
        await self.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0)))
        )

    async def by_key(self, key: str) -> Row | None:
        return await self.one(select(payments).where(payments.c.idempotency_key == key))

    async def active(self, order_id: UUID) -> Row | None:
        return await self.one(
            select(payments).where(
                payments.c.order_id == order_id,
                payments.c.status.in_(("pending", "completed")),
            )
        )

    async def snapshot(self, order_id: UUID, lock: bool = False) -> Row | None:
        statement = select(snapshots).where(snapshots.c.order_id == order_id)
        return await self.one(statement.with_for_update() if lock else statement)

    async def get(self, key: UUID, lock: bool = False) -> Row | None:
        statement = select(payments).where(payments.c.id == key)
        return await self.one(statement.with_for_update() if lock else statement)

    async def create(
        self,
        data: CreatePayment,
        key: str,
        actor: UUID,
        snapshot: Row,
        payment_id: UUID,
        checkout_url: str | None,
    ) -> Row:
        row = await self.one(
            payments.insert()
            .values(
                id=payment_id,
                order_id=data.order_id,
                provider=data.provider,
                checkout_url=checkout_url,
                amount=snapshot["total"],
                method=data.method,
                idempotency_key=key,
                paid_by=actor,
                status="pending",
            )
            .returning(payments)
        )
        assert row is not None
        return row

    async def finish(self, key: UUID, status: str) -> Row:
        row = await self.one(
            update(payments)
            .where(payments.c.id == key)
            .values(status=status)
            .returning(payments)
        )
        assert row is not None
        return row

    async def invoice(self, order_id: UUID) -> Row | None:
        return await self.one(select(invoices).where(invoices.c.order_id == order_id))

    async def issue(self, row: Row, snapshot: Row) -> None:
        await self.execute(
            invoices.insert().values(
                id=uuid4(),
                order_id=row["order_id"],
                payment_id=row["id"],
                total=row["amount"],
                items_json=snapshot["items_json"],
            )
        )
