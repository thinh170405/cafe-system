from sqlalchemy import Column, DateTime, String, Table, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base

outbox = Table(
    "outbox",
    Base.metadata,
    Column("id", Uuid, primary_key=True),
    Column("event_type", String(100), nullable=False),
    Column("payload", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), server_default=func.now(), nullable=False
    ),
    Column("published_at", DateTime(timezone=True)),
)

processed_events = Table(
    "processed_events",
    Base.metadata,
    Column("event_id", Uuid, primary_key=True),
    Column(
        "processed_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    ),
)
