from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base

tables = Table(
    "tables",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", String(100), unique=True, nullable=False),
    Column("zone", String(100), nullable=False),
    Column("checkout_locked", Boolean, nullable=False, server_default="false"),
    Column(
        "status",
        Enum("free", "occupied", "reserved", name="table_status"),
        nullable=False,
    ),
)
orders = Table(
    "orders",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("table_id", ForeignKey("tables.id"), nullable=False, index=True),
    Column(
        "status",
        Enum(
            "PENDING",
            "AWAITING_APPROVAL",
            "CONFIRMED",
            "PREPARING",
            "READY",
            "SERVED",
            "PAID",
            "CANCELLED",
            "REJECTED",
            name="order_status",
        ),
        nullable=False,
        index=True,
    ),
    Column("subtotal", Numeric(16, 2), nullable=False),
    Column("note", Text),
    Column("created_by", Uuid, nullable=False),
    Column("source", String(10), nullable=False, server_default="STAFF"),
    Column("table_session_id", Uuid),
    Column("request_key", String(100), unique=True),
    Column("request_hash", String(64)),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
    Column(
        "updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)
items = Table(
    "order_items",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("order_id", ForeignKey("orders.id"), index=True, nullable=False),
    Column("product_id", Uuid, nullable=False),
    Column("product_name", String(160), nullable=False),
    Column("unit_price", Numeric(14, 2), nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("options_json", JSONB, nullable=False),
    Column("note", Text),
)
additions = Table(
    "order_item_changes",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("order_id", ForeignKey("orders.id"), index=True, nullable=False),
    Column(
        "status",
        Enum("PENDING", "ACCEPTED", "REJECTED", name="change_status"),
        nullable=False,
    ),
    Column("items", JSONB, nullable=False),
    Column("reason", Text),
)
