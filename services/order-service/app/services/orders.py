import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError

from app.clients.menu import menu
from app.clients.tables import current_session, verify_guest, verify_session
from app.core.access import failure
from app.core.config import settings
from app.core.database import sessions
from app.core.http import logger
from app.events.worker import Event, enqueue
from app.models.domain import additions, items, orders, tables
from app.repositories.orders import OrderRepository
from app.repositories.store import Row, Store
from app.schemas.domain import (
    ChangeView,
    ItemInput,
    OrderInput,
    OrderItem,
    OrderView,
    TableBill,
    TableData,
    TablePatch,
)

TRANSITIONS = {
    "CONFIRMED": ("PREPARING", {"barista"}),
    "PREPARING": ("READY", {"barista"}),
    "READY": ("SERVED", {"waiter"}),
}


def quantities(rows: list[OrderItem]) -> list[dict[str, str | int]]:
    return [
        {"product_id": str(row.product_id), "quantity": row.quantity} for row in rows
    ]


class OrderService:
    def __init__(self, repo: OrderRepository) -> None:
        self.repo = repo

    async def list_orders(
        self,
        status: str | None,
        table_id: UUID | None,
        table_session_id: UUID | None = None,
    ) -> list[Row]:
        return await self.repo.list_orders(status, table_id, table_session_id)

    async def list_tables(self) -> list[Row]:
        return await self.repo.list_tables()

    async def table_bill(
        self, table_id: UUID, lock_checkout: bool = False
    ) -> TableBill:
        table = await self.table(table_id, lock_checkout)
        rows = await self.repo.list_orders(None, table_id)
        unpaid = [
            row
            for row in rows
            if row["status"] not in {"PAID", "CANCELLED", "REJECTED"}
        ]
        if lock_checkout:
            if not unpaid:
                raise failure(
                    409, "TABLE_NO_UNPAID_ORDERS", "Table has no unpaid orders"
                )
            if any(row["status"] != "SERVED" for row in unpaid):
                raise failure(
                    409, "TABLE_ORDERS_NOT_SERVED", "Serve every order before checkout"
                )
            if not table["checkout_locked"]:
                await self.repo.execute(
                    update(tables)
                    .where(tables.c.id == table_id)
                    .values(checkout_locked=True)
                )
        details = [await self.detail(row["id"]) for row in unpaid]
        return TableBill(
            table_id=table_id,
            orders=details,
            total=sum((row.subtotal for row in details), Decimal(0)),
            checkout_locked=table["checkout_locked"] or lock_checkout,
        )

    async def snapshot(
        self, requested: list[ItemInput], user_id: UUID, role: str
    ) -> list[OrderItem]:
        """Resolve menu data and snapshot selected prices before inserting an order."""
        result = []
        products = {}
        for line in requested:
            if line.product_id not in products:
                products[line.product_id] = await menu.get(
                    line.product_id, role, user_id
                )
            product = products[line.product_id]
            if not product.is_available:
                raise failure(409, "PRODUCT_UNAVAILABLE", "Product is unavailable")
            options = {option.id: option for option in product.options}
            if any(key not in options for key in line.option_ids):
                raise failure(
                    422, "INVALID_OPTION", "Option does not belong to product"
                )
            selected = [options[key] for key in line.option_ids]
            if sum(option.type == "size" for option in selected) > 1:
                raise failure(422, "INVALID_OPTION", "Choose at most one size")
            result.append(
                OrderItem(
                    id=uuid4(),
                    product_id=product.id,
                    product_name=product.name,
                    unit_price=product.base_price
                    + sum((o.extra_price for o in selected), Decimal(0)),
                    quantity=line.quantity,
                    options_json=[o.model_dump(mode="json") for o in selected],
                    note=line.note,
                )
            )
        return result

    async def save_lines(self, order_id: UUID, rows: list[OrderItem]) -> None:
        await self.repo.execute(
            items.insert().values(
                [{"order_id": order_id, **row.model_dump()} for row in rows]
            )
        )

    async def table(self, key: UUID, lock: bool = False) -> Row:
        table = await self.repo.table(key, lock)
        if table is None:
            raise failure(404, "TABLE_NOT_FOUND", "Table not found")
        return table

    async def save_table(
        self, data: TableData | TablePatch, key: UUID | None = None
    ) -> Row:
        values = data.model_dump(exclude_none=True)
        if key is None:
            statement = tables.insert().values(id=uuid4(), **values)
        else:
            table = await self.table(key, True)
            if (
                "status" in values
                and values["status"] != table["status"]
                and await self.repo.active_order_exists(key)
            ):
                raise failure(
                    409, "TABLE_OCCUPIED", "An active order is using this table"
                )
            if not values:
                return table
            statement = update(tables).where(tables.c.id == key).values(**values)
        try:
            row = await self.repo.one(statement.returning(tables))
            assert row is not None
            return row
        except IntegrityError as exc:
            raise failure(409, "TABLE_EXISTS", "Table name already exists") from exc

    async def overview(self, key: UUID, lock: bool = False) -> Row:
        row = await self.repo.order(key, lock)
        if row is None:
            raise failure(404, "ORDER_NOT_FOUND", "Order not found")
        return row

    async def detail(self, key: UUID) -> OrderView:
        row = await self.overview(key)
        return OrderView.model_validate(
            {
                **row,
                "items": await self.repo.order_items(key),
                "item_changes": await self.repo.detail_changes(key),
            }
        )

    async def create(self, data: OrderInput, user_id: UUID, role: str) -> OrderView:
        table = await self.table(data.table_id)
        if table["status"] == "reserved":
            raise failure(409, "TABLE_RESERVED", "Table is reserved")
        if table["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        rows = await self.snapshot(data.items, user_id, role)
        session = await current_session(data.table_id)
        if session and session["status"] != "OPEN":
            raise failure(409, "TABLE_NOT_OPEN", "Table is in checkout")
        table = await self.table(data.table_id, True)
        if table["status"] == "reserved":
            raise failure(409, "TABLE_RESERVED", "Table is reserved")
        if table["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        key = uuid4()
        await self.repo.execute(
            orders.insert().values(
                id=key,
                table_id=data.table_id,
                table_session_id=UUID(session["id"]) if session else None,
                status="PENDING",
                created_by=user_id,
                note=data.note,
                subtotal=sum(row.unit_price * row.quantity for row in rows),
            )
        )
        await self.save_lines(key, rows)
        await enqueue(
            self.repo,
            "order.created",
            {
                "order_id": str(key),
                "table_id": str(data.table_id),
                "items": quantities(rows),
            },
        )
        return await self.detail(key)

    async def create_guest(
        self, data: OrderInput, token: str, request_key: str
    ) -> OrderView:
        table_id, session_id = await verify_guest(token)
        if data.table_id != table_id:
            raise failure(403, "WRONG_TABLE", "Guest token belongs to another table")
        digest = hashlib.sha256(
            json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()
        await self.repo.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))").bindparams(
                key=request_key
            )
        )
        previous = await self.repo.one(
            select(orders).where(orders.c.request_key == request_key)
        )
        if previous is not None:
            if (
                previous["request_hash"] != digest
                or previous["table_session_id"] != session_id
            ):
                raise failure(409, "IDEMPOTENCY_CONFLICT", "Key already used")
            return await self.detail(previous["id"])
        table = await self.table(table_id)
        if table["status"] == "reserved":
            raise failure(409, "TABLE_RESERVED", "Table is reserved")
        if table["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        rows = await self.snapshot(data.items, UUID(int=0), "waiter")
        # The session can close while Menu is being queried.
        current_table, current_session = await verify_guest(token)
        if (current_table, current_session) != (table_id, session_id):
            raise failure(409, "TABLE_SESSION_CHANGED", "Table session changed")
        if (await self.table(table_id, True))["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        key = uuid4()
        await self.repo.execute(
            orders.insert().values(
                id=key,
                table_id=table_id,
                table_session_id=session_id,
                source="QR",
                status="AWAITING_APPROVAL",
                created_by=UUID(int=0),
                request_key=request_key,
                request_hash=digest,
                note=data.note,
                subtotal=sum(row.unit_price * row.quantity for row in rows),
            )
        )
        await self.save_lines(key, rows)
        return await self.detail(key)

    async def decide_guest(self, key: UUID, accepted: bool) -> OrderView:
        row = await self.overview(key, True)
        if row["source"] != "QR" or row["status"] != "AWAITING_APPROVAL":
            raise failure(409, "INVALID_ORDER_STATUS", "QR request already handled")
        if not accepted:
            await self.repo.set_status(key, "REJECTED")
            await self.status_event(row, "REJECTED")
            return await self.detail(key)
        if (await self.table(row["table_id"], True))["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        # Check the session through an internal lookup before reserving stock.
        await verify_session(row["table_id"], row["table_session_id"])
        await self.repo.set_status(key, "PENDING")
        detail = await self.detail(key)
        await enqueue(
            self.repo,
            "order.created",
            {
                "order_id": str(key),
                "table_id": str(row["table_id"]),
                "items": quantities(detail.items),
            },
        )
        await self.status_event(row, "PENDING")
        return detail

    async def guest_detail(self, key: UUID, token: str) -> OrderView:
        table_id, session_id = await verify_guest(token)
        row = await self.overview(key)
        if (
            row["source"] != "QR"
            or row["table_id"] != table_id
            or row["table_session_id"] != session_id
        ):
            raise failure(404, "ORDER_NOT_FOUND", "Order not found")
        return await self.detail(key)

    async def guest_pending(self, key: UUID, token: str) -> Row:
        table_id, session_id = await verify_guest(token)
        row = await self.overview(key, True)
        if (
            row["source"] != "QR"
            or row["table_id"] != table_id
            or row["table_session_id"] != session_id
        ):
            raise failure(404, "ORDER_NOT_FOUND", "Order not found")
        if row["status"] != "AWAITING_APPROVAL":
            raise failure(409, "INVALID_ORDER_STATUS", "Order already handled")
        return row

    async def change_guest_item(
        self, key: UUID, item_id: UUID, quantity: int, token: str
    ) -> OrderView:
        await self.guest_pending(key, token)
        line = await self.repo.one(
            select(items).where(items.c.id == item_id, items.c.order_id == key)
        )
        if line is None:
            raise failure(404, "ITEM_NOT_FOUND", "Order item not found")
        if quantity == 0:
            count = await self.repo.one(
                select(func.count().label("count")).where(items.c.order_id == key)
            )
            if count["count"] <= 1:
                raise failure(409, "LAST_ITEM", "Cancel the whole request instead")
            await self.repo.execute(delete(items).where(items.c.id == item_id))
        else:
            await self.repo.execute(
                update(items).where(items.c.id == item_id).values(quantity=quantity)
            )
        total = await self.repo.one(
            select(
                func.sum(items.c.unit_price * items.c.quantity).label("total")
            ).where(items.c.order_id == key)
        )
        await self.repo.execute(
            update(orders)
            .where(orders.c.id == key)
            .values(subtotal=total["total"], updated_at=func.now())
        )
        return await self.detail(key)

    async def cancel_guest(self, key: UUID, token: str) -> OrderView:
        row = await self.guest_pending(key, token)
        await self.repo.set_status(key, "CANCELLED")
        await self.status_event(row, "CANCELLED")
        return await self.detail(key)

    async def add_items(
        self, key: UUID, requested: list[ItemInput], user_id: UUID, role: str
    ) -> ChangeView:
        row = await self.overview(key)
        if (await self.table(row["table_id"]))["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        self.ensure_addable(row["status"])
        rows = await self.snapshot(requested, user_id, role)
        row = await self.overview(key, True)
        self.ensure_addable(row["status"])
        if (await self.table(row["table_id"], True))["checkout_locked"]:
            raise failure(409, "TABLE_CHECKOUT", "Table is being settled")
        if await self.repo.pending_changes(key):
            raise failure(409, "ITEM_CHANGE_PENDING", "Another item change is pending")
        change_id = uuid4()
        await self.repo.execute(
            additions.insert().values(
                id=change_id,
                order_id=key,
                status="PENDING",
                items=[row.model_dump(mode="json") for row in rows],
            )
        )
        await enqueue(
            self.repo,
            "order.items_added",
            {
                "order_id": str(key),
                "change_id": str(change_id),
                "items": quantities(rows),
            },
        )
        return ChangeView(id=change_id, status="PENDING", reason=None)

    @staticmethod
    def ensure_addable(status: str) -> None:
        if status not in {"PENDING", "CONFIRMED"}:
            raise failure(
                409, "INVALID_ORDER_STATUS", "Order does not accept new items"
            )

    async def status_event(self, row: Row, new_status: str) -> None:
        detail = await self.detail(row["id"])
        await enqueue(
            self.repo,
            "order.status_changed",
            {
                "order_id": str(detail.id),
                "old_status": row["status"],
                "new_status": new_status,
                "source": detail.source,
                "table_session_id": str(detail.table_session_id)
                if detail.table_session_id
                else None,
                "total": str(detail.subtotal),
                "items": [item.model_dump(mode="json") for item in detail.items],
            },
        )

    async def transition(self, key: UUID, target: str, role: str) -> OrderView:
        row = await self.overview(key, True)
        allowed, roles = TRANSITIONS.get(row["status"], (None, set()))
        if allowed != target:
            raise failure(
                409, "INVALID_ORDER_STATUS", "Order cannot make this transition"
            )
        if role not in roles:
            raise failure(403, "FORBIDDEN", "Role not permitted for this transition")
        if await self.repo.pending_changes(key):
            raise failure(
                409,
                "ITEM_CHANGE_PENDING",
                "Wait for inventory to finish the item change",
            )
        await self.repo.set_status(key, target)
        await self.status_event(row, target)
        if target == "READY":
            table = await self.table(row["table_id"])
            await enqueue(
                self.repo,
                "order.ready",
                {"order_id": str(key), "table_name": table["name"]},
            )
        return await self.detail(key)

    async def cancel(self, key: UUID) -> OrderView:
        row = await self.overview(key, True)
        if row["status"] == "CANCELLED":
            return await self.detail(key)
        if row["status"] != "CONFIRMED":
            raise failure(
                409, "INVALID_ORDER_STATUS", "Only confirmed orders can be cancelled"
            )
        table = await self.table(row["table_id"], True)
        await self.repo.set_status(key, "CANCELLED")
        await self.repo.reject_changes(key, "ORDER_CANCELLED")
        if not await self.repo.active_order_exists(table["id"], key):
            await self.repo.occupy_table(table["id"], "free")
        await enqueue(self.repo, "order.cancelled", {"order_id": str(key)})
        await self.status_event(row, "CANCELLED")
        return await self.detail(key)

    async def reject(self, row: Row, reason: str) -> None:
        key = row["id"]
        table = await self.table(row["table_id"])
        await self.repo.set_status(key, "REJECTED")
        await self.repo.reject_changes(key, reason)
        await enqueue(
            self.repo,
            "order.rejected",
            {"order_id": str(key), "table_name": table["name"], "reason": reason},
        )
        await self.status_event(row, "REJECTED")

    async def confirm(self, row: Row) -> None:
        key = row["id"]
        table = await self.table(row["table_id"], True)
        if table["status"] == "reserved":
            await self.reject(row, "TABLE_RESERVED")
            return
        await self.repo.set_status(key, "CONFIRMED")
        await self.repo.occupy_table(table["id"], "occupied")
        detail = await self.detail(key)
        await enqueue(
            self.repo,
            "order.confirmed",
            {
                "order_id": str(key),
                "table_id": str(table["id"]),
                "table_name": table["name"],
                "items": [
                    {
                        "name": item.product_name,
                        "quantity": item.quantity,
                        "options": item.options_json,
                    }
                    for item in detail.items
                ],
            },
        )
        await self.status_event(row, "CONFIRMED")

    async def resolve_change(self, row: Row, event: Event) -> None:
        key = row["id"]
        change_id = UUID(event.payload["change_id"])
        change = await self.repo.one(
            select(additions).where(
                additions.c.id == change_id,
                additions.c.order_id == key,
            )
        )
        if change is None or change["status"] != "PENDING":
            return
        if event.event_type == "inventory.failed":
            await self.repo.reject_changes(key, event.payload["reason"])
            return
        if row["status"] not in {"PENDING", "CONFIRMED"}:
            return
        rows = [OrderItem.model_validate(item) for item in change["items"]]
        await self.save_lines(key, rows)
        await self.repo.execute(
            update(orders)
            .where(orders.c.id == key)
            .values(
                subtotal=orders.c.subtotal
                + sum(item.unit_price * item.quantity for item in rows),
                updated_at=func.now(),
            )
        )
        await self.repo.execute(
            update(additions)
            .where(additions.c.id == change_id)
            .values(status="ACCEPTED")
        )


async def handle_order_event(store: Store, event: Event) -> None:
    repo = OrderRepository(store.session)
    row = await repo.order(UUID(event.payload["order_id"]), lock=True)
    if row is None:
        return
    service = OrderService(repo)
    if event.event_type == "payment.failed":
        # The served order remains available for another payment attempt.
        return
    if event.event_type == "payment.completed":
        if row["status"] == "SERVED":
            table = await service.table(row["table_id"], True)
            await repo.set_status(row["id"], "PAID")
            if not await repo.active_order_exists(table["id"], row["id"]):
                await repo.occupy_table(table["id"], "free")
                await repo.execute(
                    update(tables)
                    .where(tables.c.id == table["id"])
                    .values(checkout_locked=False)
                )
            await service.status_event(row, "PAID")
        return
    if "change_id" in event.payload:
        await service.resolve_change(row, event)
    elif row["status"] == "PENDING":
        if event.event_type == "inventory.reserved":
            await service.confirm(row)
        else:
            await service.reject(row, event.payload["reason"])


async def expire_pending() -> None:
    """Reject expired orders and publish the terminal event in the same transaction."""
    while True:
        try:
            async with sessions.begin() as session:
                repo = OrderRepository(session)
                cutoff = datetime.now(timezone.utc) - timedelta(
                    seconds=settings.saga_timeout_seconds
                )
                for row in await repo.expired(cutoff):
                    await OrderService(repo).reject(row, "SAGA_TIMEOUT")
        except Exception:
            logger.exception("Saga timeout sweep failed")
        await asyncio.sleep(2)
