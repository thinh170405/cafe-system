"""Track physical stock separately from quantities held for open orders."""

import sqlalchemy as sa
from alembic import op

revision = "0004_reserved_stock"
down_revision = "0003_movement_delta"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ingredients",
        sa.Column(
            "reserved_quantity",
            sa.Numeric(16, 3),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "stock_reservations",
        sa.Column(
            "legacy_deducted", sa.Boolean(), nullable=False, server_default="true"
        ),
    )
    op.alter_column("stock_reservations", "legacy_deducted", server_default="false")


def downgrade() -> None:
    op.drop_column("stock_reservations", "legacy_deducted")
    op.drop_column("ingredients", "reserved_quantity")
