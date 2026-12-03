"""Revoke all issued tokens when a user logs out or changes credentials."""

import sqlalchemy as sa
from alembic import op

revision = "0003_token_version"
down_revision = "0002_manager"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("users", "token_version")
