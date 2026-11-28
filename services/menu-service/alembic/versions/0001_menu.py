import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_menu"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False, unique=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "category_id", sa.Uuid(), sa.ForeignKey("categories.id"), nullable=False
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("base_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("image_url", sa.Text()),
        sa.Column(
            "is_available", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_products_category_id", "products", ["category_id"])
    op.create_table(
        "product_options",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "product_id",
            sa.Uuid(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "type", sa.Enum("size", "topping", name="option_type"), nullable=False
        ),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("extra_price", sa.Numeric(12, 2), nullable=False),
    )
    op.create_index("ix_product_options_product_id", "product_options", ["product_id"])


def downgrade() -> None:
    op.drop_table("product_options")
    op.drop_table("products")
    op.drop_table("categories")
    postgresql.ENUM(name="option_type").drop(op.get_bind())
