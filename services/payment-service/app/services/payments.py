from collections.abc import Sequence
from datetime import date
from uuid import UUID, uuid4
from app.clients import vnpay
from app.core.access import failure
from app.events.worker import Event, enqueue
from app.repositories.store import Row, Store
from app.repositories.payments import PaymentRepository
from app.schemas.payments import CreatePayment, PaymentHistory, Snapshot


class PaymentService:
    def __init__(self, repo: PaymentRepository) -> None:
        self.repo = repo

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
        snapshot = await self.repo.snapshot(data.order_id, lock=True)
        if snapshot is None or snapshot["status"] != "SERVED":
            raise failure(
                409, "ORDER_NOT_PAYABLE", "Await a served order before taking payment"
            )
        if await self.repo.active(data.order_id):
            raise failure(409, "PAYMENT_EXISTS", "Order has an active payment")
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
        if row is None or row["provider"] != "vnpay":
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
