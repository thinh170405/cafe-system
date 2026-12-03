"""Merge manager accounts into the single admin role."""

from alembic import op

revision = "0004_merge_manager_into_admin"
down_revision = "0003_token_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing manager credentials stay valid, but old sessions are revoked.
    op.execute(
        "UPDATE users SET role = 'admin', token_version = token_version + 1 "
        "WHERE role::text = 'manager'"
    )
    op.execute("CREATE TYPE user_role_merged AS ENUM ('admin', 'cashier', 'waiter', 'barista')")
    op.execute(
        "ALTER TABLE users ALTER COLUMN role TYPE user_role_merged "
        "USING role::text::user_role_merged"
    )
    op.execute("DROP TYPE user_role")
    op.execute("ALTER TYPE user_role_merged RENAME TO user_role")


def downgrade() -> None:
    op.execute(
        "CREATE TYPE user_role_with_manager AS ENUM "
        "('admin', 'cashier', 'waiter', 'barista', 'manager')"
    )
    op.execute(
        "ALTER TABLE users ALTER COLUMN role TYPE user_role_with_manager "
        "USING role::text::user_role_with_manager"
    )
    op.execute("DROP TYPE user_role")
    op.execute("ALTER TYPE user_role_with_manager RENAME TO user_role")
