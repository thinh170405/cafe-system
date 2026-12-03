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


class CreateTablePayment(BaseModel):
    table_id: UUID
    method: Literal["cash", "vnpay"]


class TablePaymentDetail(BaseModel):
    id: UUID
    table_id: UUID
    amount: Decimal
    method: str
    provider: str | None
    checkout_url: str | None
    status: str
    paid_by: UUID
    orders_json: list[dict[str, Any]]
    created_at: datetime


class TableInvoiceView(BaseModel):
    id: UUID
    payment_id: UUID
    table_id: UUID
    total: Decimal
    orders_json: list[dict[str, Any]]
    issued_at: datetime


class Callback(BaseModel):
    status: Literal["completed", "failed"]


class PaymentView(CreatePayment):
    id: UUID
    status: Literal["pending", "completed", "failed"]
    amount: Decimal
    paid_by: UUID
    created_at: datetime


class HistoryEntry(BaseModel):
    id: UUID
    order_id: UUID | None
    table_id: UUID | None
    order_count: int
    method: Literal["cash", "qr"]
    provider: str | None
    status: Literal["pending", "completed", "failed"]
    amount: Decimal
    paid_by: UUID
    created_at: datetime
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
        "AWAITING_APPROVAL",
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
