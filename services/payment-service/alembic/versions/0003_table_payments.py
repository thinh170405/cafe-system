"""One checkout attempt and invoice can cover all served orders at a table."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_table_payments"
down_revision = "0002_vnpay"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "table_payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(16, 2), nullable=False),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("provider", sa.String(16)),
        sa.Column("checkout_url", sa.String()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False, unique=True),
        sa.Column("paid_by", sa.Uuid(), nullable=False),
        sa.Column("orders_json", JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_table_payments_table_id", "table_payments", ["table_id"])
    op.create_index(
        "uq_table_payments_pending",
        "table_payments",
        ["table_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "table_payment_orders",
        sa.Column(
            "payment_id",
            sa.Uuid(),
            sa.ForeignKey("table_payments.id"),
            primary_key=True,
        ),
        sa.Column("order_id", sa.Uuid(), primary_key=True),
        sa.Column("amount", sa.Numeric(16, 2), nullable=False),
    )
    op.create_index(
        "ix_table_payment_orders_order_id", "table_payment_orders", ["order_id"]
    )
    op.create_table(
        "table_invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "payment_id",
            sa.Uuid(),
            sa.ForeignKey("table_payments.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("table_id", sa.Uuid(), nullable=False),
        sa.Column("total", sa.Numeric(16, 2), nullable=False),
        sa.Column("orders_json", JSONB(), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_table_invoices_table_id", "table_invoices", ["table_id"])


def downgrade() -> None:
    op.drop_index("ix_table_invoices_table_id", table_name="table_invoices")
    op.drop_table("table_invoices")
    op.drop_index("ix_table_payment_orders_order_id", table_name="table_payment_orders")
    op.drop_table("table_payment_orders")
    op.drop_index("uq_table_payments_pending", table_name="table_payments")
    op.drop_index("ix_table_payments_table_id", table_name="table_payments")
    op.drop_table("table_payments")
