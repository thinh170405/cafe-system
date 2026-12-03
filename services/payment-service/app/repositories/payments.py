from datetime import date
from uuid import UUID, uuid4
from sqlalchemy import (
    Date,
    String,
    Uuid,
    case,
    cast,
    func,
    literal,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from app.models.domain import (
    invoices,
    payments,
    snapshots,
    table_invoices,
    table_payment_orders,
    table_payments,
)
from app.repositories.store import Row, Store
from app.schemas.payments import CreatePayment, HistoryEntry, PaymentHistory, Snapshot

RANK = {
    "AWAITING_APPROVAL": -1,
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
    async def lock_table(self, table_id: UUID) -> None:
        await self.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(table_id), 9)))
        )

    async def table_by_key(self, key: str) -> Row | None:
        return await self.one(
            select(table_payments).where(table_payments.c.idempotency_key == key)
        )

    async def table_payment(self, key: UUID, lock: bool = False) -> Row | None:
        query = select(table_payments).where(table_payments.c.id == key)
        return await self.one(query.with_for_update() if lock else query)

    async def pending_table_payment(self, table_id: UUID) -> Row | None:
        return await self.one(
            select(table_payments)
            .where(
                table_payments.c.table_id == table_id,
                table_payments.c.status == "pending",
            )
            .with_for_update()
        )

    async def current_table_payment(self, table_id: UUID) -> Row | None:
        return await self.one(
            select(table_payments).where(
                table_payments.c.table_id == table_id,
                table_payments.c.status == "pending",
            )
        )

    async def latest_completed_table_payment(self, table_id: UUID) -> Row | None:
        return await self.one(
            select(table_payments)
            .where(
                table_payments.c.table_id == table_id,
                table_payments.c.status == "completed",
            )
            .order_by(table_payments.c.created_at.desc(), table_payments.c.id.desc())
            .limit(1)
        )

    async def previously_paid_order(self, order_ids: list[UUID]) -> bool:
        if not order_ids:
            return False
        row = await self.one(
            select(table_payment_orders.c.order_id)
            .join(
                table_payments, table_payments.c.id == table_payment_orders.c.payment_id
            )
            .where(
                table_payment_orders.c.order_id.in_(order_ids),
                table_payments.c.status == "completed",
            )
            .limit(1)
        )
        return row is not None

    async def order_in_active_table_payment(self, order_id: UUID) -> bool:
        row = await self.one(
            select(table_payment_orders.c.order_id)
            .join(
                table_payments, table_payments.c.id == table_payment_orders.c.payment_id
            )
            .where(
                table_payment_orders.c.order_id == order_id,
                table_payments.c.status.in_(("pending", "completed")),
            )
            .limit(1)
        )
        return row is not None

    async def create_table_payment(
        self,
        *,
        payment_id: UUID,
        table_id: UUID,
        amount,
        method: str,
        checkout_url: str | None,
        key: str,
        actor: UUID,
        orders: list[dict],
    ) -> Row:
        row = await self.one(
            table_payments.insert()
            .values(
                id=payment_id,
                table_id=table_id,
                amount=amount,
                method=method,
                provider="vnpay" if method == "vnpay" else None,
                checkout_url=checkout_url,
                status="pending",
                idempotency_key=key,
                paid_by=actor,
                orders_json=orders,
            )
            .returning(table_payments)
        )
        await self.execute(
            table_payment_orders.insert().values(
                [
                    {
                        "payment_id": payment_id,
                        "order_id": UUID(order["id"]),
                        "amount": order["subtotal"],
                    }
                    for order in orders
                ]
            )
        )
        assert row is not None
        return row

    async def finish_table_payment(self, key: UUID, status: str) -> Row:
        row = await self.one(
            update(table_payments)
            .where(table_payments.c.id == key)
            .values(status=status)
            .returning(table_payments)
        )
        assert row is not None
        return row

    async def issue_table_invoice(self, row: Row) -> Row:
        invoice = await self.one(
            table_invoices.insert()
            .values(
                id=uuid4(),
                payment_id=row["id"],
                table_id=row["table_id"],
                total=row["amount"],
                orders_json=row["orders_json"],
            )
            .returning(table_invoices)
        )
        assert invoice is not None
        return invoice

    async def table_invoice(self, payment_id: UUID) -> Row | None:
        return await self.one(
            select(table_invoices).where(table_invoices.c.payment_id == payment_id)
        )

    async def history(
        self, paid_by: UUID | None, day: date | None, page: int, page_size: int
    ) -> PaymentHistory:
        """Read a page and its full-period totals from the same database snapshot."""
        recorded_at = func.coalesce(invoices.c.issued_at, payments.c.created_at)
        individual = select(
            payments.c.id,
            payments.c.order_id,
            literal(None).cast(Uuid).label("table_id"),
            literal(1).label("order_count"),
            cast(payments.c.method, String).label("method"),
            payments.c.provider,
            cast(payments.c.status, String).label("status"),
            payments.c.amount,
            payments.c.paid_by,
            payments.c.created_at,
            recorded_at.label("recorded_at"),
        ).select_from(
            payments.outerjoin(invoices, invoices.c.payment_id == payments.c.id)
        )
        table_recorded_at = func.coalesce(
            table_invoices.c.issued_at, table_payments.c.created_at
        )
        grouped = (
            select(
                table_payments.c.id,
                literal(None).cast(Uuid).label("order_id"),
                table_payments.c.table_id,
                func.jsonb_array_length(table_payments.c.orders_json).label(
                    "order_count"
                ),
                case((table_payments.c.method == "vnpay", "qr"), else_="cash").label(
                    "method"
                ),
                table_payments.c.provider,
                table_payments.c.status,
                table_payments.c.amount,
                table_payments.c.paid_by,
                table_payments.c.created_at,
                table_recorded_at.label("recorded_at"),
            )
            .select_from(
                table_payments.outerjoin(
                    table_invoices, table_invoices.c.payment_id == table_payments.c.id
                )
            )
            .where(table_payments.c.status != "superseded")
        )
        combined = individual.union_all(grouped).cte("combined_payments")
        query = select(combined)
        if paid_by is not None:
            query = query.where(combined.c.paid_by == paid_by)
        if day is not None:
            local_time = func.timezone("Asia/Ho_Chi_Minh", combined.c.recorded_at)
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

    async def replace_legacy_pending(self, order_ids: list[UUID]) -> None:
        if order_ids:
            await self.execute(
                update(payments)
                .where(
                    payments.c.order_id.in_(order_ids),
                    payments.c.status == "pending",
                )
                .values(status="failed")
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
