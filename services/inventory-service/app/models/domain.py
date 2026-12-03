from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Table,
    Uuid,
    func,
)

from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base

ingredients = Table(
    "ingredients",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", String(160), unique=True, nullable=False),
    Column("unit", String(32), nullable=False),
    Column("stock_quantity", Numeric(16, 3), nullable=False),
    Column("reserved_quantity", Numeric(16, 3), nullable=False, server_default="0"),
    Column("min_stock", Numeric(16, 3), nullable=False),
)
recipes = Table(
    "recipes",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("product_id", Uuid, nullable=False, index=True),
    Column("ingredient_id", ForeignKey("ingredients.id"), nullable=False),
    Column("quantity", Numeric(16, 3), nullable=False),
)
reservations = Table(
    "stock_reservations",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("order_id", Uuid, unique=True, nullable=False),
    Column(
        "status",
        Enum("reserved", "committed", "released", name="reservation_status"),
        nullable=False,
    ),
    Column("legacy_deducted", Boolean, nullable=False, server_default="false"),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)
reservation_items = Table(
    "stock_reservation_items",
    Base.metadata,
    Column("reservation_id", ForeignKey("stock_reservations.id"), primary_key=True),
    Column("ingredient_id", ForeignKey("ingredients.id"), primary_key=True),
    Column("quantity", Numeric(16, 3), nullable=False),
)
movements = Table(
    "stock_movements",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("ingredient_id", ForeignKey("ingredients.id"), nullable=False, index=True),
    Column(
        "type",
        Enum("import", "consume", "release", "adjust", name="movement_type"),
        nullable=False,
    ),
    Column("quantity", Numeric(16, 3), nullable=False),
    Column("delta", Numeric(16, 3)),
    Column("ref", Uuid),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)
stock_counts = Table(
    "stock_counts",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("ingredient_id", ForeignKey("ingredients.id"), nullable=False, index=True),
    Column("expected_quantity", Numeric(16, 3), nullable=False),
    Column("actual_quantity", Numeric(16, 3), nullable=False),
    Column("variance", Numeric(16, 3), nullable=False),
    Column("note", String(500)),
    Column("counted_by", Uuid, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
)
terminal_orders = Table(
    "terminal_orders", Base.metadata, Column("order_id", Uuid, primary_key=True)
)
processed_changes = Table(
    "processed_changes", Base.metadata, Column("change_id", Uuid, primary_key=True)
)

deferred_changes = Table(
    "deferred_changes",
    Base.metadata,
    Column("change_id", Uuid, primary_key=True),
    Column("order_id", Uuid, nullable=False, index=True),
    Column("demand", JSONB, nullable=False),
    Column("correlation_id", String, nullable=False),
)
