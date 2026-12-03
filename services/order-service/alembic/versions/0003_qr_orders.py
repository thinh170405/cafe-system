"""Track QR requests separately from inventory-confirmed orders."""

import sqlalchemy as sa
from alembic import op

revision = "0003_qr_orders"
down_revision = "0002_replay_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE order_status ADD VALUE IF NOT EXISTS 'AWAITING_APPROVAL'")
    op.add_column(
        "orders",
        sa.Column("source", sa.String(10), nullable=False, server_default="STAFF"),
    )
    op.add_column("orders", sa.Column("table_session_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        "valid_order_source", "orders", "source IN ('STAFF','QR')"
    )
    op.create_index("ix_orders_table_session_id", "orders", ["table_session_id"])


def downgrade() -> None:
    op.drop_index("ix_orders_table_session_id", "orders")
    op.drop_constraint("valid_order_source", "orders")
    op.drop_column("orders", "table_session_id")
    op.drop_column("orders", "source")
