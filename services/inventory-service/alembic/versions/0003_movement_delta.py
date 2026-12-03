"""Keep the direction of stock adjustments in the movement history."""

import sqlalchemy as sa
from alembic import op

revision = "0003_movement_delta"
down_revision = "0002_deferred_changes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stock_movements", sa.Column("delta", sa.Numeric(16, 3), nullable=True)
    )
    op.execute(
        "UPDATE stock_movements SET delta = CASE "
        "WHEN type = 'consume' THEN -quantity "
        "WHEN type IN ('import', 'release') THEN quantity "
        "ELSE NULL END"
    )
    op.create_index("ix_stock_movements_created_at", "stock_movements", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_stock_movements_created_at", table_name="stock_movements")
    op.drop_column("stock_movements", "delta")
