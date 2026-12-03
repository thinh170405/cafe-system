"""Event-fed reporting read model. Never queries another service's database."""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

import aio_pika
import asyncpg
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator

log = logging.getLogger("reporting-service")
logging.basicConfig(level=logging.INFO)
pool: asyncpg.Pool | None = None


async def connect() -> asyncpg.Pool:
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        # The init script runs only for a fresh volume; support existing installs too.
        admin = await asyncpg.connect(
            host=os.getenv("POSTGRES_HOST", "postgres"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            database="postgres",
        )
        try:
            exists = await admin.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = 'reporting_db'"
            )
            if not exists:
                await admin.execute("CREATE DATABASE reporting_db")
        finally:
            await admin.close()
    return await asyncpg.create_pool(
        dsn=dsn,
        host=None if dsn else os.getenv("POSTGRES_HOST", "postgres"),
        port=None if dsn else int(os.getenv("POSTGRES_PORT", "5432")),
        user=None if dsn else os.environ["POSTGRES_USER"],
        password=None if dsn else os.environ["POSTGRES_PASSWORD"],
        database=None if dsn else "reporting_db",
        min_size=1,
        max_size=5,
    )


SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_events (
    event_id uuid PRIMARY KEY, processed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sales (
    order_id uuid PRIMARY KEY,
    status text NOT NULL DEFAULT 'PENDING',
    amount numeric(16,2) NOT NULL DEFAULT 0,
    items jsonb NOT NULL DEFAULT '[]'::jsonb,
    source text NOT NULL DEFAULT 'STAFF',
    last_order_event_at timestamptz,
    payment_id uuid UNIQUE,
    payment_method text,
    paid_at timestamptz
);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS last_order_event_at timestamptz;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'STAFF';
"""


async def project(event: dict) -> None:
    global pool
    if pool is None:
        raise RuntimeError("Database unavailable")
    event_type = event["event_type"]
    payload = event["payload"]
    async with pool.acquire() as connection:
        async with connection.transaction():
            inserted = await connection.fetchval(
                "INSERT INTO processed_events(event_id) VALUES($1) "
                "ON CONFLICT DO NOTHING RETURNING event_id",
                UUID(event["event_id"]),
            )
            if inserted is None:
                return
            if event_type == "order.status_changed":
                await connection.execute(
                    """INSERT INTO sales(order_id,status,amount,items,last_order_event_at,source)
                    VALUES($1,$2,$3,$4::jsonb,$5,$6)
                    ON CONFLICT(order_id) DO UPDATE SET
                    status=CASE WHEN sales.payment_id IS NOT NULL THEN 'PAID'
                                ELSE EXCLUDED.status END,
                    amount=CASE WHEN sales.payment_id IS NOT NULL THEN sales.amount
                                ELSE EXCLUDED.amount END,
                    items=EXCLUDED.items,
                    source=EXCLUDED.source,
                    last_order_event_at=EXCLUDED.last_order_event_at
                    WHERE sales.last_order_event_at IS NULL
                       OR sales.last_order_event_at <= EXCLUDED.last_order_event_at""",
                    UUID(payload["order_id"]),
                    payload["new_status"],
                    Decimal(payload["total"]),
                    json.dumps(payload["items"]),
                    datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00")),
                    payload.get("source", "STAFF"),
                )
            elif event_type == "payment.completed":
                await connection.execute(
                    """INSERT INTO sales(order_id,status,amount,payment_id,payment_method,paid_at)
                    VALUES($1,'PAID',$2,$3,$4,$5)
                    ON CONFLICT(order_id) DO UPDATE SET
                    payment_id=EXCLUDED.payment_id,
                    payment_method=EXCLUDED.payment_method,
                    paid_at=EXCLUDED.paid_at,
                    amount=EXCLUDED.amount""",
                    UUID(payload["order_id"]),
                    Decimal(payload["amount"]),
                    UUID(payload["payment_id"]),
                    payload["method"],
                    datetime.fromisoformat(event["occurred_at"].replace("Z", "+00:00")),
                )


async def consume() -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(
                os.environ["RABBITMQ_URL"], timeout=5
            )
            async with connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=10)
                exchange = await channel.declare_exchange(
                    "cafe.events", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead = await channel.declare_exchange(
                    "cafe.dlx", aio_pika.ExchangeType.TOPIC, durable=True
                )
                dead_queue = await channel.declare_queue(
                    "cafe.dead_letter", durable=True
                )
                await dead_queue.bind(dead, routing_key="#")
                queue = await channel.declare_queue(
                    "reporting.events",
                    durable=True,
                    arguments={"x-dead-letter-exchange": "cafe.dlx"},
                )
                for key in ("order.status_changed", "payment.completed"):
                    await queue.bind(exchange, routing_key=key)
                async with queue.iterator() as messages:
                    async for message in messages:
                        try:
                            event = json.loads(message.body)
                            if event.get("event_type") not in {
                                "order.status_changed",
                                "payment.completed",
                            }:
                                await message.ack()
                                continue
                            await project(event)
                        except (KeyError, ValueError, TypeError):
                            log.exception("Invalid reporting event")
                            await message.reject(requeue=False)
                        except Exception:
                            log.exception("Reporting projection failed")
                            await message.nack(requeue=True)
                            await asyncio.sleep(2)
                        else:
                            await message.ack()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Reporting broker disconnected")
            await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = await connect()
    async with pool.acquire() as connection:
        await connection.execute(SCHEMA)
    task = asyncio.create_task(consume())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await pool.close()
        pool = None


app = FastAPI(title="reporting-service", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)


def manager(role: Annotated[str | None, Header(alias="X-User-Role")] = None) -> None:
    if role not in {"admin", "manager"}:
        raise HTTPException(
            403, {"code": "FORBIDDEN", "message": "Manager role required"}
        )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/health/ready")
async def ready():
    if pool is None:
        raise HTTPException(503, "Database unavailable")
    async with pool.acquire() as connection:
        await connection.fetchval("SELECT 1")
    return {"status": "ready"}


@app.get("/reports/overview", dependencies=[Depends(manager)])
async def overview(
    start: Annotated[date, Query()],
    end: Annotated[date, Query()],
):
    if start > end:
        raise HTTPException(422, "start must be on or before end")
    if pool is None:
        raise HTTPException(503, "Database unavailable")
    async with pool.acquire() as connection:
        summary = await connection.fetchrow(
            """SELECT count(*) AS paid_orders,
            coalesce(sum(amount),0) AS revenue,
            coalesce(avg(amount),0) AS average_order_value
            FROM sales WHERE paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')""",
            start,
            end,
        )
        by_day = await connection.fetch(
            """SELECT (paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day,
            count(*) AS paid_orders, sum(amount) AS revenue
            FROM sales WHERE paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')
            GROUP BY day ORDER BY day""",
            start,
            end,
        )
        methods = await connection.fetch(
            """SELECT payment_method, count(*) AS paid_orders, sum(amount) AS revenue
            FROM sales WHERE paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')
            GROUP BY payment_method ORDER BY payment_method""",
            start,
            end,
        )
        products = await connection.fetch(
            """SELECT item->>'product_name' AS product_name,
            sum((item->>'quantity')::int) AS quantity
            FROM sales CROSS JOIN LATERAL jsonb_array_elements(items) AS item
            WHERE paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')
            GROUP BY item->>'product_name' ORDER BY quantity DESC, product_name LIMIT 10""",
            start,
            end,
        )
        sources = await connection.fetch(
            """SELECT source,count(*) AS paid_orders,sum(amount) AS revenue
            FROM sales WHERE paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND paid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')
            GROUP BY source ORDER BY source""",
            start,
            end,
        )
        cancelled = await connection.fetchval(
            """SELECT count(*) FROM sales WHERE status IN ('CANCELLED','REJECTED')
            AND last_order_event_at AT TIME ZONE 'Asia/Ho_Chi_Minh' >= $1::date
            AND last_order_event_at AT TIME ZONE 'Asia/Ho_Chi_Minh' < ($2::date + INTERVAL '1 day')""",
            start,
            end,
        )
    return {
        "start": start,
        "end": end,
        **dict(summary),
        "daily": [dict(row) for row in by_day],
        "payment_methods": [dict(row) for row in methods],
        "top_products": [dict(row) for row in products],
        "sources": [dict(row) for row in sources],
        "cancelled_orders": cancelled,
    }
