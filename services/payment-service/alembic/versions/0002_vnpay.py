"""Keep the provider and signed checkout link of each QR attempt."""

import sqlalchemy as sa
from alembic import op

revision = "0002_vnpay"
down_revision = "0001_payment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("provider", sa.String(16)))
    op.add_column("payments", sa.Column("checkout_url", sa.String()))


def downgrade() -> None:
    op.drop_column("payments", "checkout_url")
    op.drop_column("payments", "provider")
