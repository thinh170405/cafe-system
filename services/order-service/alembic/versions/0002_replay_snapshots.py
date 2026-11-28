"""Deliver retained order snapshots to the newly introduced payment queue."""

from alembic import op

revision = "0002_replay_snapshots"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE outbox SET published_at = NULL WHERE event_type = 'order.status_changed' AND published_at IS NOT NULL"
    )


def downgrade() -> None:
    pass
