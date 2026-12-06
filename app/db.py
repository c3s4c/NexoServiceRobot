"""اتصال به دیتابیس PostgreSQL (Neon) و ساخت ساختار اولیه."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import asyncpg

from app.config import settings

log = logging.getLogger(__name__)

pool: asyncpg.Pool | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id            BIGINT PRIMARY KEY,
    username           TEXT,
    first_name         TEXT,
    last_name          TEXT,
    balance            BIGINT NOT NULL DEFAULT 0,
    is_blocked         BOOLEAN NOT NULL DEFAULT FALSE,
    support_open       BOOLEAN NOT NULL DEFAULT FALSE,
    support_closed_at  TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS services (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    emoji       TEXT NOT NULL DEFAULT '🛒',
    description TEXT NOT NULL DEFAULT '',
    price       BIGINT NOT NULL DEFAULT 0,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    sort        INT NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS stock_items (
    id          SERIAL PRIMARY KEY,
    service_id  INT NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    content     TEXT NOT NULL,
    is_sold     BOOLEAN NOT NULL DEFAULT FALSE,
    order_id    INT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sold_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_stock_service_available
    ON stock_items (service_id, is_sold, id);

CREATE TABLE IF NOT EXISTS orders (
    id           SERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL,
    service_id   INT,
    service_name TEXT NOT NULL,
    price        BIGINT NOT NULL,
    content      TEXT,
    stock_item_id INT,
    status       TEXT NOT NULL DEFAULT 'paid',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders (user_id, id DESC);

CREATE TABLE IF NOT EXISTS transactions (
    id         SERIAL PRIMARY KEY,
    user_id    BIGINT NOT NULL,
    amount     BIGINT NOT NULL,
    kind       TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'done',
    note       TEXT NOT NULL DEFAULT '',
    ref        TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions (user_id, id DESC);

CREATE TABLE IF NOT EXISTS support_sessions (
    user_id    BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_msg_at TIMESTAMPTZ,
    msg_count  INT NOT NULL DEFAULT 0,
    announced  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS support_links (
    id           SERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL,
    admin_id     BIGINT NOT NULL,
    admin_msg_id BIGINT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (admin_id, admin_msg_id)
);
CREATE INDEX IF NOT EXISTS idx_support_links_user ON support_links (user_id);

CREATE TABLE IF NOT EXISTS remote_requests (
    id            SERIAL PRIMARY KEY,
    user_id       BIGINT NOT NULL,
    description   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    price         BIGINT,
    reject_reason TEXT,
    decided_by    BIGINT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_remote_status ON remote_requests (status, id DESC);

CREATE TABLE IF NOT EXISTS card_payments (
    id             SERIAL PRIMARY KEY,
    user_id        BIGINT NOT NULL,
    amount         BIGINT NOT NULL,
    receipt_type   TEXT,
    receipt_file_id TEXT,
    receipt_text   TEXT,
    status         TEXT NOT NULL DEFAULT 'pending',
    reject_reason  TEXT,
    admin_id       BIGINT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_card_payments_status ON card_payments (status, id DESC);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);
"""

DEFAULT_SERVICES = (
    ("جیمیل", "📧", "اکانت جیمیل تحویل فوری", 150_000, 10),
    ("اپل ایدی", "🍎", "اپل ایدی اختصاصی تحویل فوری", 250_000, 20),
)

DEFAULT_SETTINGS = {
    "card_number": "",
    "card_holder": "",
    "remote_admin": "@NexoSupport",
    "last_backup_at": "",
}


async def connect() -> None:
    global pool
    pool = await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=1,
        max_size=8,
        command_timeout=60,
        # Neon pooler (pgbouncer) از prepared statement پشتیبانی نمی‌کند
        statement_cache_size=0,
        server_settings={"application_name": "NexoServiceBot"},
    )
    async with pool.acquire() as con:
        await con.execute(SCHEMA)
        await _seed(con)
    log.info("دیتابیس آماده شد (%s)", settings.database_url.split("@")[-1].split("/")[0])


async def close() -> None:
    global pool
    if pool is not None:
        await pool.close()
        pool = None


async def _seed(con: asyncpg.Connection) -> None:
    count = await con.fetchval("SELECT COUNT(*) FROM services")
    if not count:
        for name, emoji, desc, price, sort in DEFAULT_SERVICES:
            await con.execute(
                "INSERT INTO services (name, emoji, description, price, sort)"
                " VALUES ($1, $2, $3, $4, $5)",
                name,
                emoji,
                desc,
                price,
                sort,
            )
    for key, value in DEFAULT_SETTINGS.items():
        await con.execute(
            "INSERT INTO settings (key, value) VALUES ($1, $2)"
            " ON CONFLICT (key) DO NOTHING",
            key,
            value,
        )


# ---------------------------------------------------------------- helpers


def _get_pool() -> asyncpg.Pool:
    if pool is None:
        raise RuntimeError("اتصال دیتابیس برقرار نیست")
    return pool


# خطاهایی که معمولاً با قطع اتصال استراحت‌پذیر Neon رخ می‌دهند
_CONN_ERRORS = (
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.InterfaceError,
    ConnectionError,
    OSError,
)


async def _call(method: str, query: str, *args: Any) -> Any:
    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            async with _get_pool().acquire() as con:
                return await getattr(con, method)(query, *args)
        except _CONN_ERRORS as exc:
            last_exc = exc
            if attempt == 0:
                log.warning("اتصال دیتابیس قطع شد؛ تلاش دوباره… (%s)", exc)
                await asyncio.sleep(0.5)
    raise last_exc  # type: ignore[misc]


async def fetch(query: str, *args: Any) -> list[asyncpg.Record]:
    return await _call("fetch", query, *args)


async def fetchrow(query: str, *args: Any) -> asyncpg.Record | None:
    return await _call("fetchrow", query, *args)


async def fetchval(query: str, *args: Any) -> Any:
    return await _call("fetchval", query, *args)


async def execute(query: str, *args: Any) -> str:
    return await _call("execute", query, *args)
