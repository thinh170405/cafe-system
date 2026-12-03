"""Table sessions and short lived guest credentials for fixed table QR codes."""

import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

import asyncpg
import httpx
import qrcode
import qrcode.image.svg
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel
from prometheus_fastapi_instrumentator import Instrumentator

pool: asyncpg.Pool | None = None
GUEST_HOURS = 4


def fail(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


async def connect() -> asyncpg.Pool:
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        admin = await asyncpg.connect(
            host=os.getenv("POSTGRES_HOST", "postgres"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            database="postgres",
        )
        try:
            if not await admin.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = 'table_db'"
            ):
                await admin.execute("CREATE DATABASE table_db")
        finally:
            await admin.close()
    return await asyncpg.create_pool(
        dsn=dsn,
        host=None if dsn else os.getenv("POSTGRES_HOST", "postgres"),
        port=None if dsn else int(os.getenv("POSTGRES_PORT", "5432")),
        user=None if dsn else os.environ["POSTGRES_USER"],
        password=None if dsn else os.environ["POSTGRES_PASSWORD"],
        database=None if dsn else "table_db",
        min_size=1,
        max_size=5,
    )


SCHEMA = """
CREATE TABLE IF NOT EXISTS table_sessions (
    id uuid PRIMARY KEY,
    table_id uuid NOT NULL,
    status text NOT NULL CHECK (status IN ('OPEN','CHECKOUT','CLOSED')),
    pin_hash text NOT NULL,
    failed_attempts integer NOT NULL DEFAULT 0,
    locked_until timestamptz,
    opened_by uuid NOT NULL,
    opened_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_table_session
    ON table_sessions(table_id) WHERE status <> 'CLOSED';
ALTER TABLE table_sessions ALTER COLUMN pin_hash DROP NOT NULL;
CREATE TABLE IF NOT EXISTS guest_sessions (
    id uuid PRIMARY KEY,
    table_session_id uuid NOT NULL REFERENCES table_sessions(id),
    token_hash text NOT NULL UNIQUE,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = await connect()
    async with pool.acquire() as connection:
        await connection.execute(SCHEMA)
    try:
        yield
    finally:
        await pool.close()
        pool = None


app = FastAPI(title="table-service", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)


def staff(
    user: Annotated[UUID | None, Header(alias="X-User-Id")] = None,
    role: Annotated[str | None, Header(alias="X-User-Role")] = None,
) -> UUID:
    if user is None:
        raise fail(401, "UNAUTHORIZED", "Authentication required")
    if role not in {"waiter", "cashier", "admin"}:
        raise fail(403, "FORBIDDEN", "Role cannot manage table sessions")
    return user


class GuestView(BaseModel):
    guest_token: str
    table_session_id: UUID
    expires_at: datetime


async def table_exists(table_id: UUID) -> bool:
    # Compatibility lookup until physical tables are migrated from Order.
    async with httpx.AsyncClient(timeout=3) as client:
        try:
            response = await client.get(
                os.getenv("ORDER_SERVICE_URL", "http://order-service:8000") + "/tables",
                headers={"X-User-Id": str(uuid4()), "X-User-Role": "waiter"},
            )
            response.raise_for_status()
            match = next(
                (row for row in response.json() if row["id"] == str(table_id)), None
            )
            if match and match["status"] == "reserved":
                raise fail(409, "TABLE_RESERVED", "Reserved table cannot be opened")
            return match is not None
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise fail(503, "ORDER_UNAVAILABLE", "Cannot verify table") from exc


async def table_has_unpaid_orders(table_id: UUID) -> bool:
    async with httpx.AsyncClient(timeout=3) as client:
        try:
            response = await client.get(
                os.getenv("ORDER_SERVICE_URL", "http://order-service:8000")
                + f"/tables/{table_id}/bill",
                headers={"X-User-Id": str(uuid4()), "X-User-Role": "cashier"},
            )
            response.raise_for_status()
            return bool(response.json()["orders"])
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise fail(503, "ORDER_UNAVAILABLE", "Cannot check the table bill") from exc


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/health/ready")
async def ready():
    if pool is None:
        raise fail(503, "DATABASE_UNAVAILABLE", "Database unavailable")
    async with pool.acquire() as connection:
        await connection.fetchval("SELECT 1")
    return {"status": "ready"}


@app.get("/table-qr/{table_id}.svg")
async def qr_code(table_id: UUID, request: Request):
    if not await table_exists(table_id):
        raise fail(404, "TABLE_NOT_FOUND", "Table not found")
    public_base_url = os.getenv("TABLE_PUBLIC_BASE_URL", "").strip().rstrip("/")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    base_url = public_base_url or f"{scheme}://{request.headers['host']}"
    target = f"{base_url}/table/{table_id}"
    image = qrcode.make(target, image_factory=qrcode.image.svg.SvgPathImage)
    return Response(image.to_string(), media_type="image/svg+xml")


@app.get("/table-sessions/{table_id}/current", dependencies=[Depends(staff)])
async def current(table_id: UUID):
    async with pool.acquire() as connection:
        row = await connection.fetchrow(
            "SELECT id,table_id,status,opened_at,opened_by FROM table_sessions "
            "WHERE table_id=$1 AND status <> 'CLOSED'",
            table_id,
        )
    return dict(row) if row else None


@app.get("/table-sessions/{table_id}/public")
async def public_status(table_id: UUID):
    if not await table_exists(table_id):
        raise fail(404, "TABLE_NOT_FOUND", "Table not found")
    async with pool.acquire() as connection:
        status = await connection.fetchval(
            "SELECT status FROM table_sessions WHERE table_id=$1 "
            "AND status <> 'CLOSED'",
            table_id,
        )
    return {"is_open": status == "OPEN", "status": status or "CLOSED"}


@app.get("/table-sessions/{table_id}/history", dependencies=[Depends(staff)])
async def history(table_id: UUID):
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """SELECT id,table_id,status,opened_by,opened_at,closed_at
            FROM table_sessions WHERE table_id=$1
            ORDER BY opened_at DESC LIMIT 100""",
            table_id,
        )
    return [dict(row) for row in rows]


@app.post("/table-sessions/{table_id}/open", status_code=201)
async def open_table(table_id: UUID, user: Annotated[UUID, Depends(staff)]):
    if not await table_exists(table_id):
        raise fail(404, "TABLE_NOT_FOUND", "Table not found")
    key = uuid4()
    async with pool.acquire() as connection:
        try:
            row = await connection.fetchrow(
                """INSERT INTO table_sessions(id,table_id,status,opened_by)
                VALUES($1,$2,'OPEN',$3)
                RETURNING id,table_id,status,opened_at""",
                key,
                table_id,
                user,
            )
        except asyncpg.UniqueViolationError as exc:
            raise fail(
                409, "TABLE_ALREADY_OPEN", "Table already has a live session"
            ) from exc
    return {**dict(row), "qr_url": f"/table/{table_id}"}


@app.post("/table-sessions/{table_id}/guest", response_model=GuestView)
async def guest(table_id: UUID):
    if pool is None:
        raise fail(503, "DATABASE_UNAVAILABLE", "Database unavailable")
    if not await table_exists(table_id):
        raise fail(404, "TABLE_NOT_FOUND", "Table not found")
    async with pool.acquire() as connection:
        async with connection.transaction():
            row = await connection.fetchrow(
                "SELECT * FROM table_sessions WHERE table_id=$1 AND status <> 'CLOSED' "
                "FOR UPDATE",
                table_id,
            )
            if row is None:
                try:
                    row = await connection.fetchrow(
                        """INSERT INTO table_sessions(id,table_id,status,opened_by)
                        VALUES($1,$2,'OPEN',$3) RETURNING *""",
                        uuid4(),
                        table_id,
                        uuid4(),
                    )
                except asyncpg.UniqueViolationError as exc:
                    raise fail(
                        409, "TABLE_SESSION_BUSY", "Refresh the table page"
                    ) from exc
            if row["status"] == "CHECKOUT" and not await table_has_unpaid_orders(
                table_id
            ):
                await connection.execute(
                    "UPDATE table_sessions SET status='CLOSED',closed_at=now() WHERE id=$1",
                    row["id"],
                )
                await connection.execute(
                    "UPDATE guest_sessions SET revoked_at=now() "
                    "WHERE table_session_id=$1 AND revoked_at IS NULL",
                    row["id"],
                )
                row = await connection.fetchrow(
                    """INSERT INTO table_sessions(id,table_id,status,opened_by)
                    VALUES($1,$2,'OPEN',$3) RETURNING *""",
                    uuid4(),
                    table_id,
                    uuid4(),
                )
            if row["status"] != "OPEN":
                raise fail(409, "TABLE_CHECKOUT", "Table is being paid")
            now = datetime.now(timezone.utc)
            token = secrets.token_urlsafe(32)
            expiry = now + timedelta(hours=GUEST_HOURS)
            await connection.execute(
                """INSERT INTO guest_sessions(id,table_session_id,token_hash,expires_at)
                VALUES($1,$2,$3,$4)""",
                uuid4(),
                row["id"],
                hashlib.sha256(token.encode()).hexdigest(),
                expiry,
            )
    return GuestView(guest_token=token, table_session_id=row["id"], expires_at=expiry)


@app.get("/table-sessions/guest/verify")
async def verify_guest(
    token: Annotated[str | None, Header(alias="X-Guest-Token")] = None,
):
    if not token:
        raise fail(401, "GUEST_UNAUTHORIZED", "Guest token required")
    async with pool.acquire() as connection:
        row = await connection.fetchrow(
            """SELECT t.id AS table_session_id,t.table_id,t.status
            FROM guest_sessions g JOIN table_sessions t ON t.id=g.table_session_id
            WHERE g.token_hash=$1 AND g.revoked_at IS NULL
            AND g.expires_at > now() AND t.status='OPEN'""",
            hashlib.sha256(token.encode()).hexdigest(),
        )
    if row is None:
        raise fail(401, "GUEST_UNAUTHORIZED", "Guest session expired or closed")
    return dict(row)


@app.post("/table-sessions/{table_id}/checkout", dependencies=[Depends(staff)])
async def checkout(table_id: UUID):
    async with pool.acquire() as connection:
        row = await connection.fetchrow(
            "UPDATE table_sessions SET status='CHECKOUT' WHERE table_id=$1 "
            "AND status='OPEN' RETURNING id,table_id,status",
            table_id,
        )
    if row is None:
        raise fail(409, "TABLE_NOT_OPEN", "Table has no open session")
    return dict(row)


@app.post("/table-sessions/{table_id}/close", dependencies=[Depends(staff)])
async def close_table(table_id: UUID):
    # Order settlement is checked before closing; a failed lookup never closes.
    async with pool.acquire() as connection:
        active = await connection.fetchrow(
            "SELECT id FROM table_sessions WHERE table_id=$1 AND status <> 'CLOSED'",
            table_id,
        )
    if active is None:
        raise fail(409, "TABLE_NOT_OPEN", "Table has no live session")
    async with httpx.AsyncClient(timeout=3) as client:
        try:
            response = await client.get(
                os.getenv("ORDER_SERVICE_URL", "http://order-service:8000")
                + f"/orders?table_session_id={active['id']}",
                headers={"X-User-Id": str(uuid4()), "X-User-Role": "cashier"},
            )
            response.raise_for_status()
            unsettled = any(
                row["status"] not in {"PAID", "CANCELLED", "REJECTED"}
                for row in response.json()
            )
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise fail(503, "ORDER_UNAVAILABLE", "Cannot check unpaid orders") from exc
    if unsettled:
        raise fail(409, "TABLE_UNSETTLED", "Table has unfinished or unpaid orders")
    async with pool.acquire() as connection:
        async with connection.transaction():
            row = await connection.fetchrow(
                "UPDATE table_sessions SET status='CLOSED',closed_at=now() "
                "WHERE table_id=$1 AND status <> 'CLOSED' RETURNING id,table_id,status,closed_at",
                table_id,
            )
            if row is None:
                raise fail(409, "TABLE_NOT_OPEN", "Table has no live session")
            await connection.execute(
                "UPDATE guest_sessions SET revoked_at=now() "
                "WHERE table_session_id=$1 AND revoked_at IS NULL",
                row["id"],
            )
    return dict(row)
