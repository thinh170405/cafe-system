"""Keep additions that arrive before the initial reservation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_deferred_changes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deferred_changes",
        sa.Column("change_id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("demand", JSONB(), nullable=False),
        sa.Column("correlation_id", sa.String(), nullable=False),
    )
    op.create_index("ix_deferred_changes_order_id", "deferred_changes", ["order_id"])


def downgrade() -> None:
    op.drop_table("deferred_changes")
