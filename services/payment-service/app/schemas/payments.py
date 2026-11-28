from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel
from pydantic import model_validator


class CreatePayment(BaseModel):
    order_id: UUID
    method: Literal["cash", "qr"]
    provider: Literal["vnpay"] | None = None

    @model_validator(mode="after")
    def validate_provider(self) -> "CreatePayment":
        if self.provider and self.method != "qr":
            raise ValueError("VNPAY requires the QR method")
        return self


class Callback(BaseModel):
    status: Literal["completed", "failed"]


class PaymentView(CreatePayment):
    id: UUID
    status: Literal["pending", "completed", "failed"]
    amount: Decimal
    paid_by: UUID
    created_at: datetime


class HistoryEntry(PaymentView):
    recorded_at: datetime


class PaymentDetail(PaymentView):
    checkout_url: str | None = None


class PaymentHistory(BaseModel):
    items: list[HistoryEntry]
    total_count: int
    cash_received: Decimal
    qr_received: Decimal
    total_received: Decimal


class InvoiceView(BaseModel):
    id: UUID
    order_id: UUID
    payment_id: UUID
    total: Decimal
    issued_at: datetime
    items_json: list[dict[str, Any]]


class Snapshot(BaseModel):
    order_id: UUID
    new_status: Literal[
        "PENDING",
        "CONFIRMED",
        "PREPARING",
        "READY",
        "SERVED",
        "CANCELLED",
        "REJECTED",
        "PAID",
    ]
    total: Decimal
    items: list[dict[str, Any]]
