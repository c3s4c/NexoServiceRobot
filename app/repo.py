"""لایه‌ی دسترسی به داده و منطق اصلی فروشگاه."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import asyncpg

from app import db
from app.utils import money, now_tehran, short

TABLES = (
    "users",
    "services",
    "stock_items",
    "orders",
    "transactions",
    "support_sessions",
    "support_links",
    "remote_requests",
    "card_payments",
    "settings",
)


# ------------------------------------------------------------------- users


async def ensure_user(
    user_id: int, username: str | None, first_name: str | None, last_name: str | None
) -> asyncpg.Record:
    return await db.fetchrow(
        """
        INSERT INTO users (user_id, username, first_name, last_name)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (user_id) DO UPDATE
        SET username = EXCLUDED.username,
            first_name = EXCLUDED.first_name,
            last_name = EXCLUDED.last_name,
            updated_at = NOW()
        RETURNING *
        """,
        user_id,
        username,
        first_name,
        last_name,
    )


async def get_user(user_id: int) -> asyncpg.Record | None:
    return await db.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)


async def all_user_ids() -> list[int]:
    rows = await db.fetch("SELECT user_id FROM users ORDER BY user_id")
    return [r["user_id"] for r in rows]


async def user_summary(user_id: int) -> dict[str, Any]:
    row = await db.fetchrow(
        """
        SELECT COUNT(*)::BIGINT AS orders_count,
               COALESCE(SUM(price), 0)::BIGINT AS total_spent
        FROM orders WHERE user_id = $1
        """,
        user_id,
    )
    return {"orders_count": row["orders_count"], "total_spent": row["total_spent"]}


async def set_user_blocked(user_id: int, blocked: bool) -> None:
    await db.execute(
        "UPDATE users SET is_blocked = $1, updated_at = NOW() WHERE user_id = $2",
        blocked,
        user_id,
    )


async def adjust_balance(user_id: int, delta: int, admin_id: int) -> tuple[str, int]:
    """(وضعیت, موجودی جدید) — وضعیت‌ها: ok / not_found / negative"""
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            balance = await con.fetchval(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user_id
            )
            if balance is None:
                return "not_found", 0
            new_balance = int(balance) + delta
            if new_balance < 0:
                return "negative", int(balance)
            await con.execute(
                "UPDATE users SET balance = $1, updated_at = NOW() WHERE user_id = $2",
                new_balance,
                user_id,
            )
            await con.execute(
                """
                INSERT INTO transactions (user_id, amount, kind, note, ref)
                VALUES ($1, $2, 'admin', $3, $4)
                """,
                user_id,
                delta,
                "تنظیم موجودی توسط ادمین",
                str(admin_id),
            )
            return "ok", new_balance


# ---------------------------------------------------------------- settings


async def get_setting(key: str, default: str = "") -> str:
    value = await db.fetchval("SELECT value FROM settings WHERE key = $1", key)
    return value if value is not None else default


async def set_setting(key: str, value: str) -> None:
    await db.execute(
        """
        INSERT INTO settings (key, value) VALUES ($1, $2)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """,
        key,
        value,
    )


async def settings_map() -> dict[str, str]:
    rows = await db.fetch("SELECT key, value FROM settings")
    return {r["key"]: r["value"] for r in rows}


# ---------------------------------------------------------------- services


async def services_with_stock(active_only: bool = True) -> list[dict[str, Any]]:
    rows = await db.fetch(
        """
        SELECT s.*,
               COUNT(st.id) FILTER (WHERE NOT st.is_sold)::BIGINT AS stock
        FROM services s
        LEFT JOIN stock_items st ON st.service_id = s.id
        WHERE ($1::BOOLEAN = FALSE OR s.is_active = TRUE)
        GROUP BY s.id
        ORDER BY s.sort, s.id
        """,
        active_only,
    )
    out = []
    for r in rows:
        item = dict(r)
        item["price_fa"] = money(r["price"])
        item["stock"] = int(r["stock"] or 0)
        out.append(item)
    return out


async def get_service(service_id: int) -> asyncpg.Record | None:
    return await db.fetchrow("SELECT * FROM services WHERE id = $1", service_id)


async def service_stock_count(service_id: int) -> int:
    return int(
        await db.fetchval(
            "SELECT COUNT(*) FROM stock_items WHERE service_id = $1 AND NOT is_sold",
            service_id,
        )
        or 0
    )


async def service_sold_count(service_id: int) -> int:
    return int(
        await db.fetchval(
            "SELECT COUNT(*) FROM stock_items WHERE service_id = $1 AND is_sold",
            service_id,
        )
        or 0
    )


async def create_service(name: str, price: int, emoji: str = "🛒", description: str = "") -> int:
    return int(
        await db.fetchval(
            """
            INSERT INTO services (name, price, emoji, description, sort)
            VALUES ($1, $2, $3, $4, (SELECT COALESCE(MAX(sort), 0) + 10 FROM services))
            RETURNING id
            """,
            name,
            price,
            emoji,
            description,
        )
    )


async def update_service(service_id: int, **fields: Any) -> None:
    allowed = {"name", "price", "emoji", "description", "is_active"}
    sets = []
    values: list[Any] = []
    for i, (key, value) in enumerate(fields.items(), start=1):
        if key not in allowed:
            continue
        sets.append(f"{key} = ${i}")
        values.append(value)
    if not sets:
        return
    values.append(service_id)
    await db.execute(
        f"UPDATE services SET {', '.join(sets)} WHERE id = ${len(values)}", *values
    )


async def delete_service(service_id: int) -> None:
    await db.execute("DELETE FROM services WHERE id = $1", service_id)


async def add_stock(service_id: int, contents: list[str]) -> int:
    if not contents:
        return 0
    await db.execute(
        "INSERT INTO stock_items (service_id, content)"
        " SELECT $1, unnest($2::text[])",
        service_id,
        contents,
    )
    return len(contents)


async def stock_items_page(service_id: int, offset: int, limit: int) -> tuple[list[dict], int]:
    total = int(
        await db.fetchval(
            "SELECT COUNT(*) FROM stock_items WHERE service_id = $1 AND NOT is_sold",
            service_id,
        )
        or 0
    )
    rows = await db.fetch(
        """
        SELECT id, content, created_at FROM stock_items
        WHERE service_id = $1 AND NOT is_sold
        ORDER BY id LIMIT $2 OFFSET $3
        """,
        service_id,
        limit,
        offset,
    )
    return (
        [
            {"id": r["id"], "preview": short(r["content"], 30), "content": r["content"]}
            for r in rows
        ],
        total,
    )


async def delete_stock_item(item_id: int) -> str | None:
    return await db.fetchval(
        "DELETE FROM stock_items WHERE id = $1 AND NOT is_sold RETURNING content", item_id
    )


async def purchase(user_id: int, service_id: int) -> tuple[str, dict[str, Any]]:
    """خرید اتمیک: کم کردن موجودی کیف پول، تحویل یک آیتم موجودی و ثبت سفارش."""
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            svc = await con.fetchrow("SELECT * FROM services WHERE id = $1", service_id)
            if svc is None or not svc["is_active"]:
                return "not_found", {}

            stock_left = int(
                await con.fetchval(
                    "SELECT COUNT(*) FROM stock_items"
                    " WHERE service_id = $1 AND NOT is_sold",
                    service_id,
                )
                or 0
            )
            if stock_left == 0:
                return "no_stock", {"service": dict(svc), "stock_left": 0}

            balance = await con.fetchval(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user_id
            )
            if balance is None:
                return "no_user", {}
            if balance < svc["price"]:
                return "low_balance", {
                    "service": dict(svc),
                    "balance": int(balance),
                }

            item = await con.fetchrow(
                """
                SELECT id, content FROM stock_items
                WHERE service_id = $1 AND NOT is_sold
                ORDER BY id LIMIT 1
                FOR UPDATE SKIP LOCKED
                """,
                service_id,
            )
            if item is None:
                return "no_stock", {"service": dict(svc), "stock_left": 0}

            new_balance = int(balance) - int(svc["price"])
            await con.execute(
                "UPDATE users SET balance = $1, updated_at = NOW() WHERE user_id = $2",
                new_balance,
                user_id,
            )
            order = await con.fetchrow(
                """
                INSERT INTO orders
                    (user_id, service_id, service_name, price, content, stock_item_id)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id, created_at
                """,
                user_id,
                service_id,
                svc["name"],
                svc["price"],
                item["content"],
                item["id"],
            )
            await con.execute(
                """
                UPDATE stock_items
                SET is_sold = TRUE, sold_at = NOW(), order_id = $1
                WHERE id = $2
                """,
                order["id"],
                item["id"],
            )
            await con.execute(
                """
                INSERT INTO transactions (user_id, amount, kind, note, ref)
                VALUES ($1, $2, 'purchase', $3, $4)
                """,
                user_id,
                -int(svc["price"]),
                f"خرید {svc['name']}",
                str(order["id"]),
            )
            remaining = max(0, stock_left - 1)
            return "ok", {
                "service": dict(svc),
                "content": item["content"],
                "order_id": order["id"],
                "created_at": order["created_at"],
                "balance": new_balance,
                "stock_left": remaining,
            }


# ------------------------------------------------------------------ orders


async def orders_page(user_id: int, offset: int, limit: int) -> tuple[list[asyncpg.Record], int]:
    total = int(
        await db.fetchval("SELECT COUNT(*) FROM orders WHERE user_id = $1", user_id) or 0
    )
    rows = await db.fetch(
        """
        SELECT * FROM orders WHERE user_id = $1
        ORDER BY id DESC LIMIT $2 OFFSET $3
        """,
        user_id,
        limit,
        offset,
    )
    return rows, total


async def tx_page(user_id: int, offset: int, limit: int) -> tuple[list[asyncpg.Record], int]:
    total = int(
        await db.fetchval(
            "SELECT COUNT(*) FROM transactions WHERE user_id = $1", user_id
        )
        or 0
    )
    rows = await db.fetch(
        """
        SELECT * FROM transactions WHERE user_id = $1
        ORDER BY id DESC LIMIT $2 OFFSET $3
        """,
        user_id,
        limit,
        offset,
    )
    return rows, total


# ----------------------------------------------------------------- topups


async def create_topup(
    user_id: int,
    amount: int,
    receipt_type: str,
    receipt_file_id: str | None,
    receipt_text: str | None,
) -> int:
    return int(
        await db.fetchval(
            """
            INSERT INTO card_payments
                (user_id, amount, receipt_type, receipt_file_id, receipt_text)
            VALUES ($1, $2, $3, $4, $5) RETURNING id
            """,
            user_id,
            amount,
            receipt_type,
            receipt_file_id,
            receipt_text,
        )
    )


async def get_topup(payment_id: int) -> asyncpg.Record | None:
    return await db.fetchrow("SELECT * FROM card_payments WHERE id = $1", payment_id)


async def pending_topups_count(user_id: int) -> int:
    return int(
        await db.fetchval(
            "SELECT COUNT(*) FROM card_payments WHERE user_id = $1 AND status = 'pending'",
            user_id,
        )
        or 0
    )


async def approve_topup(payment_id: int, admin_id: int) -> dict[str, Any] | None:
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            pay = await con.fetchrow(
                "SELECT * FROM card_payments WHERE id = $1 FOR UPDATE", payment_id
            )
            if pay is None or pay["status"] != "pending":
                return None
            await con.execute(
                """
                UPDATE card_payments
                SET status = 'approved', admin_id = $1, decided_at = NOW()
                WHERE id = $2
                """,
                admin_id,
                payment_id,
            )
            await con.execute(
                """
                UPDATE users SET balance = balance + $1, updated_at = NOW()
                WHERE user_id = $2
                """,
                pay["amount"],
                pay["user_id"],
            )
            await con.execute(
                """
                INSERT INTO transactions (user_id, amount, kind, note, ref)
                VALUES ($1, $2, 'topup', $3, $4)
                """,
                pay["user_id"],
                pay["amount"],
                "شارژ کارت به کارت",
                str(payment_id),
            )
            balance = await con.fetchval(
                "SELECT balance FROM users WHERE user_id = $1", pay["user_id"]
            )
            return {
                "user_id": pay["user_id"],
                "amount": int(pay["amount"]),
                "balance": int(balance),
            }


async def reject_topup(payment_id: int, admin_id: int, reason: str) -> dict[str, Any] | None:
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            pay = await con.fetchrow(
                "SELECT * FROM card_payments WHERE id = $1 FOR UPDATE", payment_id
            )
            if pay is None or pay["status"] != "pending":
                return None
            await con.execute(
                """
                UPDATE card_payments
                SET status = 'rejected', admin_id = $1, reject_reason = $3,
                    decided_at = NOW()
                WHERE id = $2
                """,
                admin_id,
                payment_id,
                reason,
            )
            return {
                "user_id": pay["user_id"],
                "amount": int(pay["amount"]),
            }


# ----------------------------------------------------------------- remote


async def create_remote(user_id: int, description: str) -> int:
    return int(
        await db.fetchval(
            "INSERT INTO remote_requests (user_id, description) VALUES ($1, $2)"
            " RETURNING id",
            user_id,
            description,
        )
    )


async def get_remote(request_id: int) -> asyncpg.Record | None:
    return await db.fetchrow("SELECT * FROM remote_requests WHERE id = $1", request_id)


async def approve_remote(request_id: int, price: int, admin_id: int) -> dict[str, Any] | None:
    row = await db.fetchrow(
        """
        UPDATE remote_requests
        SET status = 'approved', price = $2, decided_by = $3, updated_at = NOW()
        WHERE id = $1 AND status = 'pending'
        RETURNING *
        """,
        request_id,
        price,
        admin_id,
    )
    return dict(row) if row else None


async def reject_remote(request_id: int, reason: str, admin_id: int) -> dict[str, Any] | None:
    row = await db.fetchrow(
        """
        UPDATE remote_requests
        SET status = 'rejected', reject_reason = $2, decided_by = $3,
            updated_at = NOW()
        WHERE id = $1 AND status = 'pending'
        RETURNING *
        """,
        request_id,
        reason,
        admin_id,
    )
    return dict(row) if row else None


async def pay_remote(request_id: int, user_id: int) -> tuple[str, dict[str, Any]]:
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            req = await con.fetchrow(
                "SELECT * FROM remote_requests WHERE id = $1 FOR UPDATE", request_id
            )
            if req is None or req["user_id"] != user_id:
                return "not_found", {}
            if req["status"] == "paid":
                return "paid", {"price": int(req["price"] or 0)}
            if req["status"] != "approved":
                return "bad_status", {}
            price = int(req["price"] or 0)
            balance = await con.fetchval(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE", user_id
            )
            if balance is None:
                return "no_user", {}
            if balance < price:
                return "low_balance", {"balance": int(balance), "price": price}
            new_balance = int(balance) - price
            await con.execute(
                "UPDATE users SET balance = $1, updated_at = NOW() WHERE user_id = $2",
                new_balance,
                user_id,
            )
            await con.execute(
                """
                UPDATE remote_requests
                SET status = 'paid', updated_at = NOW()
                WHERE id = $1
                """,
                request_id,
            )
            await con.execute(
                """
                INSERT INTO transactions (user_id, amount, kind, note, ref)
                VALUES ($1, $2, 'remote', $3, $4)
                """,
                user_id,
                -price,
                f"پرداخت درخواست ریموت #{request_id}",
                str(request_id),
            )
            return "ok", {"price": price, "balance": new_balance}


async def cancel_remote(request_id: int, user_id: int) -> bool:
    row = await db.fetchrow(
        """
        UPDATE remote_requests SET status = 'cancelled', updated_at = NOW()
        WHERE id = $1 AND user_id = $2 AND status IN ('pending', 'approved')
        RETURNING id
        """,
        request_id,
        user_id,
    )
    return row is not None


async def remote_requests_page(offset: int, limit: int) -> tuple[list[asyncpg.Record], int]:
    total = int(
        await db.fetchval("SELECT COUNT(*) FROM remote_requests") or 0
    )
    rows = await db.fetch(
        "SELECT * FROM remote_requests ORDER BY id DESC LIMIT $1 OFFSET $2",
        limit,
        offset,
    )
    return rows, total


# ------------------------------------------------------------------ stats


async def stats() -> dict[str, int]:
    row = await db.fetchrow(
        """
        SELECT
          (SELECT COUNT(*) FROM users)::BIGINT AS users_total,
          (SELECT COUNT(*) FROM users
             WHERE (created_at AT TIME ZONE 'Asia/Tehran')::date
                 = (NOW() AT TIME ZONE 'Asia/Tehran')::date)::BIGINT AS users_today,
          (SELECT COUNT(*) FROM orders)::BIGINT AS orders_total,
          (SELECT COALESCE(SUM(price), 0) FROM orders)::BIGINT AS orders_income,
          (SELECT COUNT(*) FROM orders
             WHERE (created_at AT TIME ZONE 'Asia/Tehran')::date
                 = (NOW() AT TIME ZONE 'Asia/Tehran')::date)::BIGINT AS orders_today,
          (SELECT COALESCE(SUM(price), 0) FROM orders
             WHERE (created_at AT TIME ZONE 'Asia/Tehran')::date
                 = (NOW() AT TIME ZONE 'Asia/Tehran')::date)::BIGINT AS orders_today_income,
          (SELECT COALESCE(SUM(amount), 0) FROM card_payments
             WHERE status = 'approved')::BIGINT AS topups_total,
          (SELECT COUNT(*) FROM card_payments WHERE status = 'pending')::BIGINT
             AS topups_pending,
          (SELECT COUNT(*) FROM remote_requests WHERE status = 'pending')::BIGINT
             AS remote_pending,
          (SELECT COUNT(*) FROM remote_requests WHERE status = 'approved')::BIGINT
             AS remote_waiting,
          (SELECT COALESCE(SUM(balance), 0) FROM users)::BIGINT AS wallet_total,
          (SELECT COUNT(*) FROM users WHERE support_open)::BIGINT AS support_open
        """
    )
    return {k: int(v or 0) for k, v in dict(row).items()}


# ---------------------------------------------------------------- support


async def open_support(user_id: int) -> bool:
    """True اگر مکالمه‌ی جدید باز شد."""
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            current = await con.fetchval(
                "SELECT support_open FROM users WHERE user_id = $1 FOR UPDATE", user_id
            )
            if current:
                return False
            await con.execute(
                "UPDATE users SET support_open = TRUE, updated_at = NOW() WHERE user_id = $1",
                user_id,
            )
            await con.execute(
                """
                INSERT INTO support_sessions (user_id) VALUES ($1)
                ON CONFLICT (user_id) DO UPDATE
                SET started_at = NOW(), last_msg_at = NULL, msg_count = 0,
                    announced = FALSE
                """,
                user_id,
            )
            return True


async def is_support_open(user_id: int) -> bool:
    value = await db.fetchval(
        "SELECT support_open FROM users WHERE user_id = $1", user_id
    )
    return bool(value)


async def close_support(user_id: int) -> bool:
    pool = db.pool
    assert pool is not None
    async with pool.acquire() as con:
        async with con.transaction():
            current = await con.fetchval(
                "SELECT support_open FROM users WHERE user_id = $1 FOR UPDATE", user_id
            )
            if not current:
                return False
            await con.execute(
                """
                UPDATE users
                SET support_open = FALSE, support_closed_at = NOW(), updated_at = NOW()
                WHERE user_id = $1
                """,
                user_id,
            )
            await con.execute("DELETE FROM support_sessions WHERE user_id = $1", user_id)
            await con.execute("DELETE FROM support_links WHERE user_id = $1", user_id)
            return True


async def support_needs_header(user_id: int) -> bool:
    return bool(
        await db.fetchval(
            "SELECT NOT announced FROM support_sessions WHERE user_id = $1", user_id
        )
    )


async def touch_support(user_id: int) -> None:
    await db.execute(
        """
        UPDATE support_sessions
        SET last_msg_at = NOW(), msg_count = msg_count + 1, announced = TRUE
        WHERE user_id = $1
        """,
        user_id,
    )


async def add_support_link(user_id: int, admin_id: int, admin_msg_id: int) -> None:
    await db.execute(
        """
        INSERT INTO support_links (user_id, admin_id, admin_msg_id)
        VALUES ($1, $2, $3)
        ON CONFLICT (admin_id, admin_msg_id) DO UPDATE SET user_id = EXCLUDED.user_id
        """,
        user_id,
        admin_id,
        admin_msg_id,
    )


async def find_support_user(admin_id: int, admin_msg_id: int) -> int | None:
    return await db.fetchval(
        "SELECT user_id FROM support_links WHERE admin_id = $1 AND admin_msg_id = $2",
        admin_id,
        admin_msg_id,
    )


# ----------------------------------------------------------------- backup


async def backup_snapshot() -> dict[str, list[dict[str, Any]]]:
    snapshot: dict[str, list[dict[str, Any]]] = {}
    for table in TABLES:
        rows = await db.fetch(f"SELECT * FROM {table}")
        snapshot[table] = [_jsonify(dict(row)) for row in rows]
    return snapshot


def _jsonify(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, datetime):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


def make_backup_filename() -> str:
    return f"nexoservice-backup-{now_tehran().strftime('%Y%m%d-%H%M')}.zip"
