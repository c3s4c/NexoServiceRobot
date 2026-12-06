"""ابزارهای مشترک: قالب‌بندی، زمان، ضد اسپم و ارسال پیام."""

from __future__ import annotations

import asyncio
import html
import logging
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import datetime, time
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
)

from app.config import settings

log = logging.getLogger(__name__)

TEHRAN = ZoneInfo(settings.timezone)

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def esc(text: Any) -> str:
    """فرار دادن متن برای parse mode = HTML"""
    return html.escape(str(text) if text is not None else "", quote=False)


def fa(text: Any) -> str:
    """تبدیل ارقام لاتین به فارسی"""
    return str(text).translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    )


def money(amount: int | None) -> str:
    """۱۵۰,۰۰۰ تومان (با ارقام فارسی)"""
    amount = int(amount or 0)
    if amount < 0:
        return "−" + f"{abs(amount):,}".translate(
            str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
        ) + " تومان"
    return f"{amount:,}".translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    ) + " تومان"


def money_raw(amount: int | None) -> str:
    """مبلغ خام برای کپی کردن"""
    return f"{int(amount or 0):,}"


def parse_amount(raw: str) -> int | None:
    """تبدیل ورودی کاربر (۵۰,۰۰۰ / 50 هزار / 5000000) به عدد تومان"""
    if not raw:
        return None
    text = raw.translate(_DIGITS).lower()
    text = (
        text.replace("تومان", "")
        .replace("تومن", "")
        .replace("ریال", "")
        .replace(",", "")
        .replace("،", "")
        .replace("٫", "")
        .replace(" ", "")
        .replace("\u200c", "")
        .replace("_", "")
    )
    multiplier = 1
    if "میلیون" in text:
        multiplier = 1_000_000
        text = text.replace("میلیون", "")
    elif "هزار" in text:
        multiplier = 1_000
        text = text.replace("هزار", "")
    text = text.strip()
    if not text.isdigit():
        return None
    value = int(text) * multiplier
    return value if value > 0 else None


def now_tehran() -> datetime:
    return datetime.now(TEHRAN)


def jalali(dt: datetime | None = None, with_time: bool = True) -> str:
    dt = dt or now_tehran()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TEHRAN)
    local = dt.astimezone(TEHRAN)
    j = jdatetime.datetime.fromgregorian(datetime=local)
    return j.strftime("%Y/%m/%d %H:%M" if with_time else "%Y/%m/%d")


def working_hours() -> tuple[bool, str]:
    """(باز است؟, دلیل بسته بودن) — شنبه تا پنجشنبه ۹-۱۳ و ۱۵-۲۰، جمعه تعطیل"""
    now = now_tehran()
    if now.weekday() == 4:  # جمعه
        return False, "جمعه‌ها خدمات ریموت تعطیل است."
    t = now.time()
    morning = time(9, 0) <= t < time(13, 0)
    evening = time(15, 0) <= t < time(20, 0)
    if morning or evening:
        return True, ""
    return False, "در حال حاضر خارج از ساعات کاری هستیم."


def short(text: str, limit: int = 42) -> str:
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def user_tag(user_id: int, first_name: str = "", username: str | None = None) -> str:
    """👤 نام | @username | 123456"""
    name = esc(short(first_name or "کاربر", 32))
    parts = [f'<a href="tg://user?id={user_id}">{name}</a>']
    if username:
        parts.append("@" + esc(short(username, 32)))
    parts.append(f"<code>{user_id}</code>")
    return "👤 " + " | ".join(parts)


def user_link_for_admin(admin_username: str) -> tuple[str, str | None]:
    """تبدیل مقدار تنظیمات به (متن نمایش, لینک)"""
    value = (admin_username or "").strip()
    if not value:
        return "—", None
    if value.startswith("@") and len(value) > 1:
        return value, f"https://t.me/{value[1:]}"
    if value.lstrip("-").isdigit():
        return f"ادمین ({value})", f"tg://user?id={value}"
    return "@" + value, f"https://t.me/{value}"


async def send_screen(
    event: Message | CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_preview: bool = True,
) -> Message | None:
    """یک صفحه را با ادیت (اگر کال‌بک بود) یا ارسال جدید نشان می‌دهد."""
    kwargs: dict[str, Any] = {"reply_markup": reply_markup}
    if disable_preview:
        kwargs["link_preview_options"] = LinkPreviewOptions(is_disabled=True)
    if isinstance(event, CallbackQuery):
        message = event.message
        if message is not None:
            try:
                if message.text and message.text == text and message.reply_markup == reply_markup:
                    return message
                await message.edit_text(text, **kwargs)
                return message
            except TelegramBadRequest as exc:
                if "message is not modified" in str(exc):
                    return message
                try:
                    return await message.answer(text, **kwargs)
                except TelegramBadRequest:
                    return None
        return None
    return await event.answer(text, **kwargs)


async def safe_answer(callback: CallbackQuery, text: str | None = None, alert: bool = False) -> None:
    try:
        await callback.answer(text or "", show_alert=alert)
    except TelegramBadRequest:
        pass


async def notify_admins(
    bot: Bot,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_preview: bool = True,
) -> None:
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(
                admin_id,
                text,
                reply_markup=reply_markup,
                link_preview_options=LinkPreviewOptions(is_disabled=disable_preview),
            )
        except TelegramForbiddenError:
            log.warning("ادمین %s ربات را بلاک کرده است", admin_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("ارسال پیام به ادمین %s ناموفق: %s", admin_id, exc)


async def copy_to_admins(
    bot: Bot,
    from_chat_id: int,
    message_id: int,
    header_text: str | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> list[int]:
    """کپی پیام برای همه‌ی ادمین‌ها؛ لیست پیام‌های ارسال شده برمی‌گردد."""
    sent: list[int] = []
    for admin_id in settings.admin_ids:
        try:
            if header_text is not None and reply_markup is not None:
                await bot.send_message(
                    admin_id,
                    header_text,
                    reply_markup=reply_markup,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
            msg = await bot.copy_message(admin_id, from_chat_id, message_id)
            sent.append(msg.message_id)
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            log.warning("کپی پیام برای ادمین %s ناموفق: %s", admin_id, exc)
    return sent


def paginate(items: Sequence[Any], page: int, per_page: int) -> tuple[list[Any], int, int]:
    """(آیتم‌های صفحه, صفحه‌ی معتبر, تعداد کل صفحات)"""
    total_pages = max(1, (len(items) + per_page - 1) // per_page)
    page = min(max(1, page), total_pages)
    start = (page - 1) * per_page
    return list(items[start : start + per_page]), page, total_pages


class RateLimiter:
    """ضد اسپم ساده و درون‌حافظه‌ای."""

    def __init__(self, gap: float, limit: int, window: int) -> None:
        self.gap = gap
        self.limit = limit
        self.window = window
        self._hits: dict[int, deque[float]] = {}

    def allow(self, key: int) -> bool:
        now = monotonic()
        q = self._hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if q and now - q[-1] < self.gap:
            return False
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True

    def reset(self, key: int) -> None:
        self._hits.pop(key, None)


async def run_serial(tasks: Iterable[Callable[[], Awaitable[None]]]) -> None:
    for task in tasks:
        await task()


def message_has_content(message: Message) -> bool:
    return bool(
        message.text
        or message.photo
        or message.video
        or message.document
        or message.voice
        or message.audio
        or message.animation
        or message.sticker
        or message.video_note
        or message.contact
        or message.location
    )


def receipt_descriptor(message: Message) -> tuple[str, str | None, str | None]:
    """(نوع, file_id, متن) برای ذخیره‌ی رسید"""
    if message.photo:
        return "photo", message.photo[-1].file_id, message.caption
    if message.video:
        return "video", message.video.file_id, message.caption
    if message.document:
        return "document", message.document.file_id, message.caption
    if message.voice:
        return "voice", message.voice.file_id, message.caption
    if message.audio:
        return "audio", message.audio.file_id, message.caption
    return "text", None, message.text or message.caption


async def answer_with_retry(
    coro_factory: Callable[[], Awaitable[Any]], attempts: int = 3
) -> Any:
    for _ in range(attempts):
        try:
            return await coro_factory()
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 1)
        except (TelegramForbiddenError, TelegramBadRequest):
            raise
    return None