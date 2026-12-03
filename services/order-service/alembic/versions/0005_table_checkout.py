"""Freeze new orders while a table is being settled."""

import sqlalchemy as sa
from alembic import op

revision = "0005_table_checkout"
down_revision = "0004_guest_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tables",
        sa.Column(
            "checkout_locked", sa.Boolean(), nullable=False, server_default="false"
        ),
    )


def downgrade() -> None:
    op.drop_column("tables", "checkout_locked")
