"""میدل‌ور ثبت کاربر و مسدودی."""

from __future__ import annotations

import logging
from typing import Any
from collections.abc import Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update

from app import repo
from app.config import settings

log = logging.getLogger(__name__)


class UserContextMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None or user.is_bot:
            return await handler(event, data)

        row = await repo.ensure_user(
            user.id, user.username, user.first_name, user.last_name
        )
        data["db_user"] = row

        if row["is_blocked"] and not settings.is_admin(user.id):
            update = event if isinstance(event, Update) else None
            if update is not None and update.callback_query is not None:
                try:
                    await update.callback_query.answer(
                        "⛔️ دسترسی شما به ربات مسدود شده است.", show_alert=True
                    )
                except Exception:
                    pass
            elif update is not None and update.message is not None:
                try:
                    await update.message.answer(
                        "⛔️ دسترسی شما به ربات مسدود شده است.\n"
                        "برای پیگیری با پشتیبانی تماس بگیرید."
                    )
                except Exception:
                    pass
            return None

        return await handler(event, data)
