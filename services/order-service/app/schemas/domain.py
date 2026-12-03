from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

TableStatus = Literal["free", "occupied", "reserved"]
OrderStatus = Literal[
    "AWAITING_APPROVAL",
    "PENDING",
    "CONFIRMED",
    "PREPARING",
    "READY",
    "SERVED",
    "PAID",
    "CANCELLED",
    "REJECTED",
]


class TableData(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    zone: str = Field(min_length=1, max_length=100)
    status: TableStatus = "free"


class TablePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    zone: str | None = Field(default=None, min_length=1, max_length=100)
    status: TableStatus | None = None


class TableView(TableData):
    id: UUID
    checkout_locked: bool = False


class ItemInput(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1000)
    option_ids: list[UUID] = Field(default_factory=list, max_length=20)
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def distinct_options(self) -> "ItemInput":
        if len(set(self.option_ids)) != len(self.option_ids):
            raise ValueError("Duplicate option IDs")
        return self


class ItemsInput(BaseModel):
    items: list[ItemInput] = Field(min_length=1, max_length=50)


class OrderInput(ItemsInput):
    table_id: UUID
    note: str | None = Field(default=None, max_length=1000)


class OrderItem(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    unit_price: Decimal
    quantity: int
    options_json: list[dict[str, str]]
    note: str | None


class ChangeView(BaseModel):
    id: UUID
    status: Literal["PENDING", "ACCEPTED", "REJECTED"]
    reason: str | None


class OrderSummary(BaseModel):
    id: UUID
    table_id: UUID
    status: OrderStatus
    subtotal: Decimal
    note: str | None
    created_by: UUID
    source: Literal["STAFF", "QR"] = "STAFF"
    table_session_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class OrderView(OrderSummary):
    items: list[OrderItem]
    item_changes: list[ChangeView]


class TableBill(BaseModel):
    table_id: UUID
    orders: list[OrderView]
    total: Decimal
    checkout_locked: bool


class StatusInput(BaseModel):
    status: OrderStatus


class GuestDecision(BaseModel):
    accept: bool


class QuantityPatch(BaseModel):
    quantity: int = Field(ge=0, le=1000)
