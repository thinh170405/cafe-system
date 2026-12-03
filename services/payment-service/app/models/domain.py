from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Table,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from app.core.database import Base

snapshots = Table(
    "order_snapshots",
    Base.metadata,
    Column("order_id", Uuid, primary_key=True),
    Column("total", Numeric(16, 2), nullable=False),
    Column("items_json", JSONB, nullable=False),
    Column("status", String(16), nullable=False),
)
payments = Table(
    "payments",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("order_id", Uuid, nullable=False),
    Column("amount", Numeric(16, 2), nullable=False),
    Column("method", Enum("cash", "qr", name="payment_method"), nullable=False),
    Column("provider", String(16)),
    Column("checkout_url", String),
    Column(
        "status",
        Enum("pending", "completed", "failed", name="payment_status"),
        nullable=False,
    ),
    Column("idempotency_key", String(200), nullable=False, unique=True),
    Column("paid_by", Uuid, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
    Index(
        "uq_payments_active_order",
        "order_id",
        unique=True,
        postgresql_where=text("status IN ('pending','completed')"),
    ),
)
invoices = Table(
    "invoices",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("order_id", Uuid, unique=True, nullable=False),
    Column("payment_id", ForeignKey("payments.id"), unique=True, nullable=False),
    Column("total", Numeric(16, 2), nullable=False),
    Column("items_json", JSONB, nullable=False),
    Column(
        "issued_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)

table_payments = Table(
    "table_payments",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("table_id", Uuid, nullable=False, index=True),
    Column("amount", Numeric(16, 2), nullable=False),
    Column("method", String(8), nullable=False),
    Column("provider", String(16)),
    Column("checkout_url", String),
    Column("status", String(16), nullable=False),
    Column("idempotency_key", String(200), nullable=False, unique=True),
    Column("paid_by", Uuid, nullable=False),
    Column("orders_json", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
    Index(
        "uq_table_payments_pending",
        "table_id",
        unique=True,
        postgresql_where=text("status = 'pending'"),
    ),
)
table_payment_orders = Table(
    "table_payment_orders",
    Base.metadata,
    Column("payment_id", ForeignKey("table_payments.id"), primary_key=True),
    Column("order_id", Uuid, primary_key=True, index=True),
    Column("amount", Numeric(16, 2), nullable=False),
)
table_invoices = Table(
    "table_invoices",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payment_id", ForeignKey("table_payments.id"), unique=True, nullable=False),
    Column("table_id", Uuid, nullable=False, index=True),
    Column("total", Numeric(16, 2), nullable=False),
    Column("orders_json", JSONB, nullable=False),
    Column(
        "issued_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)
