"""Deduplicate guest order submissions after retries."""

import sqlalchemy as sa
from alembic import op

revision = "0004_guest_idempotency"
down_revision = "0003_qr_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("request_key", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("request_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_orders_request_key", "orders", ["request_key"])


def downgrade() -> None:
    op.drop_constraint("uq_orders_request_key", "orders")
    op.drop_column("orders", "request_hash")
    op.drop_column("orders", "request_key")
