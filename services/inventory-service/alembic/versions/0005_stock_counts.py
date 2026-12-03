"""Record physical stock counts and variance against recipe-based book stock."""

import sqlalchemy as sa
from alembic import op

revision = "0005_stock_counts"
down_revision = "0004_reserved_stock"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_counts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "ingredient_id", sa.Uuid(), sa.ForeignKey("ingredients.id"), nullable=False
        ),
        sa.Column("expected_quantity", sa.Numeric(16, 3), nullable=False),
        sa.Column("actual_quantity", sa.Numeric(16, 3), nullable=False),
        sa.Column("variance", sa.Numeric(16, 3), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("counted_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_stock_counts_ingredient_id", "stock_counts", ["ingredient_id"])
    op.create_index("ix_stock_counts_created_at", "stock_counts", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_stock_counts_created_at", table_name="stock_counts")
    op.drop_index("ix_stock_counts_ingredient_id", table_name="stock_counts")
    op.drop_table("stock_counts")
