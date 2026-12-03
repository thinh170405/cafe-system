"""Add the business manager role without changing existing accounts."""

from alembic import op

revision = "0002_manager"
down_revision = "0001_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'manager'")


def downgrade() -> None:
    # PostgreSQL enum values cannot be safely removed while accounts use them.
    pass
