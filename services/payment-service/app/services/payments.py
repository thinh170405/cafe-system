from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
from app.clients import vnpay
from app.core.config import settings
from app.core.access import failure
from app.events.worker import Event, enqueue
from app.repositories.store import Row, Store
from app.repositories.payments import PaymentRepository
from app.schemas.payments import (
    CreatePayment,
    CreateTablePayment,
    PaymentHistory,
    Snapshot,
)


class PaymentService:
    def __init__(self, repo: PaymentRepository) -> None:
        self.repo = repo

    async def table_bill(self, table_id: UUID, user: UUID, lock: bool = False) -> dict:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.request(
                    "POST" if lock else "GET",
                    f"{settings.order_service_url}/tables/{table_id}/bill",
                    headers={"X-User-Id": str(user), "X-User-Role": "cashier"},
                )
                if response.status_code in {404, 409}:
                    detail = response.json().get("detail", {})
                    raise failure(
                        response.status_code,
                        detail.get("code", "TABLE_BILL_ERROR"),
                        detail.get("message", "Cannot settle this table"),
                    )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise failure(
                503, "ORDER_UNAVAILABLE", "Cannot read the table bill"
            ) from exc

    async def create_table(
        self, data: CreateTablePayment, key: str, user: UUID, ip: str
    ) -> Row:
        await self.repo.lock_key(key)
        previous = await self.repo.table_by_key(key)
        if previous is not None:
            if (previous["table_id"], previous["method"]) != (
                data.table_id,
                data.method,
            ):
                raise failure(
                    409, "IDEMPOTENCY_CONFLICT", "Key already used for another request"
                )
            return previous
        if data.method == "vnpay" and not settings.vnpay_enabled:
            raise failure(503, "VNPAY_UNCONFIGURED", "VNPAY Sandbox is not configured")
        bill = await self.table_bill(data.table_id, user, lock=True)
        orders = bill["orders"]
        order_ids = [UUID(order["id"]) for order in orders]
        await self.repo.lock_table(data.table_id)
        if await self.repo.previously_paid_order(order_ids):
            raise failure(409, "PAYMENT_EXISTS", "A table order was already paid")
        for order_id in order_ids:
            active = await self.repo.active(order_id)
            if active and active["status"] == "completed":
                raise failure(409, "PAYMENT_EXISTS", "An order already has a payment")
        # Retire unfinished per-order attempts from the previous POS flow.
        await self.repo.replace_legacy_pending(order_ids)
        pending = await self.repo.pending_table_payment(data.table_id)
        if pending is not None:
            await self.repo.finish_table_payment(pending["id"], "superseded")
        payment_id = uuid4()
        amount = Decimal(str(bill["total"]))
        checkout_url = (
            vnpay.checkout(payment_id, amount, ip) if data.method == "vnpay" else None
        )
        row = await self.repo.create_table_payment(
            payment_id=payment_id,
            table_id=data.table_id,
            amount=amount,
            method=data.method,
            checkout_url=checkout_url,
            key=key,
            actor=user,
            orders=orders,
        )
        return await self.complete_table(row) if data.method == "cash" else row

    async def get_table_payment(self, key: UUID, lock: bool = False) -> Row:
        row = await self.repo.table_payment(key, lock)
        if row is None:
            raise failure(404, "PAYMENT_NOT_FOUND", "Table payment not found")
        return row

    async def complete_table(self, row: Row) -> Row:
        completed = await self.repo.finish_table_payment(row["id"], "completed")
        await self.repo.issue_table_invoice(completed)
        for order in completed["orders_json"]:
            await enqueue(
                self.repo,
                "payment.completed",
                {
                    "order_id": order["id"],
                    "payment_id": str(completed["id"]),
                    "table_payment_id": str(completed["id"]),
                    "amount": str(order["subtotal"]),
                    "method": "qr" if completed["method"] == "vnpay" else "cash",
                },
            )
        return completed

    async def table_invoice(self, payment_id: UUID) -> Row:
        row = await self.repo.table_invoice(payment_id)
        if row is None:
            raise failure(404, "INVOICE_NOT_FOUND", "Table invoice not found")
        return row

    async def reconcile_table(self, key: UUID, ip: str) -> Row:
        row = await self.get_table_payment(key)
        if row["provider"] != "vnpay":
            raise failure(409, "NOT_VNPAY_PAYMENT", "Requires a VNPAY payment")
        if row["status"] != "pending":
            return row
        status = await vnpay.query_status(key, row["amount"], row["checkout_url"], ip)
        await self.repo.lock_table(row["table_id"])
        row = await self.get_table_payment(key, lock=True)
        if row["status"] == "pending" and status in {"00", "02"}:
            return await self.settle_table(
                row, "completed" if status == "00" else "failed"
            )
        return row

    async def settle_table(self, row: Row, status: str) -> Row:
        if status == "completed":
            return await self.complete_table(row)
        return await self.repo.finish_table_payment(row["id"], "failed")

    async def history(
        self, user: UUID, role: str, day: date | None, page: int, page_size: int
    ) -> PaymentHistory:
        """Scope a cashier's ledger to their receipts and the café's local day."""
        paid_by = None if role == "admin" else user
        return await self.repo.history(paid_by, day, page, page_size)

    async def create(
        self, data: CreatePayment, key: str, user: UUID, ip: str = "127.0.0.1"
    ) -> Row:
        """Serialize retries by key and competing payments by order."""
        await self.repo.lock_key(key)
        previous = await self.repo.by_key(key)
        if previous is not None:
            if (previous["order_id"], previous["method"], previous["provider"]) != (
                data.order_id,
                data.method,
                data.provider,
            ):
                raise failure(
                    409, "IDEMPOTENCY_CONFLICT", "Key already used for another request"
                )
            return previous
        if (
            data.method == "qr"
            and data.provider is None
            and not settings.demo_qr_enabled
        ):
            raise failure(403, "DEMO_QR_DISABLED", "Simulated QR payments are disabled")
        snapshot = await self.repo.snapshot(data.order_id, lock=True)
        if snapshot is None or snapshot["status"] != "SERVED":
            raise failure(
                409, "ORDER_NOT_PAYABLE", "Await a served order before taking payment"
            )
        if await self.repo.active(data.order_id):
            raise failure(409, "PAYMENT_EXISTS", "Order has an active payment")
        if await self.repo.order_in_active_table_payment(data.order_id):
            raise failure(409, "PAYMENT_EXISTS", "Order is part of a table payment")
        payment_id = uuid4()
        checkout_url = (
            vnpay.checkout(payment_id, snapshot["total"], ip)
            if data.provider == "vnpay"
            else None
        )
        row = await self.repo.create(
            data, key, user, snapshot, payment_id, checkout_url
        )
        if data.method == "cash":
            return await self.complete(row, snapshot)
        return row

    async def active(self, order_id: UUID) -> Row | None:
        return await self.repo.active(order_id)

    async def get(self, key: UUID, lock: bool = False) -> Row:
        row = await self.repo.get(key, lock)
        if row is None:
            raise failure(404, "PAYMENT_NOT_FOUND", "Payment not found")
        return row

    async def invoice(self, order_id: UUID) -> Row:
        row = await self.repo.invoice(order_id)
        if row is None:
            raise failure(404, "INVOICE_NOT_FOUND", "Invoice not found")
        return row

    async def complete(self, payment: Row, snapshot: Row) -> Row:
        row = await self.repo.finish(payment["id"], "completed")
        await self.repo.issue(row, snapshot)
        await enqueue(
            self.repo,
            "payment.completed",
            {
                "order_id": str(row["order_id"]),
                "payment_id": str(row["id"]),
                "amount": str(row["amount"]),
                "method": row["method"],
            },
        )
        return row

    async def callback(self, key: UUID, status: str) -> Row:
        row = await self.get(key, lock=True)
        if row["method"] != "qr" or row["provider"] is not None:
            raise failure(409, "NOT_QR_PAYMENT", "Callback requires a QR payment")
        if not settings.demo_qr_enabled:
            raise failure(404, "DEMO_QR_DISABLED", "Simulated callbacks are disabled")
        if row["status"] != "pending":
            return row
        return await self.settle_qr(row, status)

    async def vnpay_ipn(self, items: Sequence[tuple[str, str]]) -> dict[str, str]:
        """Acknowledge only authenticated, matching notifications after settlement."""
        values = vnpay.verified_ipn(items)
        if values is None:
            return {"RspCode": "97", "Message": "Invalid signature"}
        try:
            key = UUID(values.get("vnp_TxnRef", ""))
        except ValueError:
            return {"RspCode": "01", "Message": "Order not found"}
        row = await self.repo.get(key, lock=True)
        if row is None:
            group = await self.repo.table_payment(key)
            if group is None or group["provider"] != "vnpay":
                return {"RspCode": "01", "Message": "Order not found"}
            await self.repo.lock_table(group["table_id"])
            group = await self.repo.table_payment(key, lock=True)
            assert group is not None
            if not vnpay.matches_amount(values, group["amount"]):
                return {"RspCode": "04", "Message": "Invalid amount"}
            if group["status"] != "pending":
                return {"RspCode": "02", "Message": "Order already confirmed"}
            status = values.get("vnp_TransactionStatus")
            code = values.get("vnp_ResponseCode", "")
            if status == "00" and code == "00":
                await self.settle_table(group, "completed")
            elif (
                status == "02"
                and code.isascii()
                and code.isdigit()
                and len(code) == 2
                and code not in {"00", "07"}
            ):
                await self.settle_table(group, "failed")
            else:
                return {"RspCode": "99", "Message": "Awaiting final result"}
            return {"RspCode": "00", "Message": "Confirmed"}
        if row["provider"] != "vnpay":
            return {"RspCode": "01", "Message": "Order not found"}
        if not vnpay.matches_amount(values, row["amount"]):
            return {"RspCode": "04", "Message": "Invalid amount"}
        if row["status"] != "pending":
            return {"RspCode": "02", "Message": "Order already confirmed"}
        status = values.get("vnp_TransactionStatus")
        code = values.get("vnp_ResponseCode", "")
        if status == "00" and code == "00":
            await self.settle_qr(row, "completed")
        elif (
            status == "02"
            and code.isascii()
            and code.isdigit()
            and len(code) == 2
            and code not in {"00", "07"}
        ):
            await self.settle_qr(row, "failed")
        else:
            return {"RspCode": "99", "Message": "Awaiting final result"}
        return {"RspCode": "00", "Message": "Confirmed"}

    async def reconcile(self, key: UUID, ip: str) -> Row:
        row = await self.get(key)
        if row["provider"] != "vnpay":
            raise failure(409, "NOT_VNPAY_PAYMENT", "Requires a VNPAY payment")
        if row["status"] != "pending":
            return row
        status = await vnpay.query_status(key, row["amount"], row["checkout_url"], ip)
        # Fetch again under lock after the network call: an IPN may have settled it.
        row = await self.get(key, lock=True)
        if row["status"] == "pending" and status in {"00", "02"}:
            return await self.settle_qr(
                row, "completed" if status == "00" else "failed"
            )
        return row

    async def settle_qr(self, row: Row, status: str) -> Row:
        if status == "completed":
            snapshot = await self.repo.snapshot(row["order_id"])
            assert snapshot is not None
            return await self.complete(row, snapshot)
        await enqueue(
            self.repo,
            "payment.failed",
            {"order_id": str(row["order_id"]), "reason": "QR_DECLINED"},
        )
        return await self.repo.finish(row["id"], "failed")


async def handle_status(store: Store, event: Event) -> None:
    await PaymentRepository(store.session).project(
        Snapshot.model_validate(event.payload)
    )
