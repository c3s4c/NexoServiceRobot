"""پشتیبانی: مکالمه‌ی زنده با ادمین‌ها، ضد اسپم و پاسخ با ریپلای."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import keyboards as kb
from app import repo
from app.config import settings
from app.filters import IsAdmin, SupportActive
from app.utils import (
    RateLimiter,
    esc,
    jalali,
    notify_admins,
    safe_answer,
    send_screen,
    user_tag,
)

log = logging.getLogger(__name__)

router = Router(name="support")
router.message.filter(F.chat.type == "private")

_limiter = RateLimiter(
    settings.support_min_gap, settings.support_window_limit, settings.support_window
)
_warn_limiter = RateLimiter(20, 1, 60)

INTRO = (
    f"🎧 <b>پشتیبانی {settings.brand}</b>\n"
    "\n"
    "✅ مکالمه‌ی شما باز شد.\n"
    "\n"
    "هر پیامی (متن، عکس، ویدیو، فایل…) بفرست؛ تیم پشتیبانی پاسخ می‌ده.\n"
    "🕘 معمولاً در ساعات کاری پاسخ داده می‌شه.\n"
    "\n"
    "برای بستن مکالمه دکمه‌ی زیر رو بزن."
)


def _media_label(message: Message) -> str:
    if message.photo:
        return "📷 عکس"
    if message.video:
        return "🎬 ویدیو"
    if message.document:
        return "📄 فایل"
    if message.voice:
        return "🎙 ویس"
    if message.audio:
        return "🎵 صدا"
    if message.animation:
        return "🎞 گیف"
    if message.sticker:
        return "🙂 استیکر"
    if message.video_note:
        return "⭕️ ویدیو پیام"
    if message.contact:
        return "📇 مخاطب"
    if message.location:
        return "📍 موقعیت"
    return "📎 پیوست"


async def open_support(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user_id = event.from_user.id
    created = await repo.open_support(user_id)
    if not created:
        await send_screen(
            event,
            "🎧 مکالمه‌ی پشتیبانی شما از قبل باز است.\n"
            "پیامت رو بفرست؛ برای بستن، دکمه‌ی «اتمام مکالمه» رو بزن.",
            kb.support_end(),
        )
        return

    await send_screen(event, INTRO, kb.support_end())

    user = await repo.get_user(user_id)
    tag = user_tag(
        user_id,
        (user and user["first_name"]) or event.from_user.first_name or "",
        (user and user["username"]) or event.from_user.username,
    )
    await notify_admins(
        event.bot,
        "🎧 <b>مکالمه‌ی پشتیبانی جدید</b>\n"
        "\n"
        f"{tag}\n"
        f"🗓 {jalali()}\n"
        "\n"
        "برای پاسخ، روی پیام کاربر ریپلای کن.",
        kb.support_admin_close(user_id),
    )


async def _send_to_user(bot: Bot, user_id: int, message: Message) -> bool:
    try:
        if message.text:
            await bot.send_message(
                user_id,
                message.html_text,
                reply_markup=kb.support_end(),
            )
        else:
            await bot.copy_message(
                user_id,
                message.chat.id,
                message.message_id,
                reply_markup=kb.support_end(),
            )
        return True
    except TelegramForbiddenError:
        return False
    except TelegramBadRequest as exc:
        log.warning("ارسال پاسخ پشتیبانی به %s ناموفق: %s", user_id, exc)
        return False


@router.message(F.reply_to_message, IsAdmin())
async def admin_reply(message: Message, bot: Bot) -> None:
    replied = message.reply_to_message
    if replied is None:
        return
    user_id = await repo.find_support_user(message.from_user.id, replied.message_id)
    if user_id is None:
        await message.reply(
            "ℹ️ این پیام مربوط به مکالمه‌ی پشتیبانی نیست.\n"
            "برای پاسخ به کاربر، روی پیام همان کاربر ریپلای کن."
        )
        return
    if not await repo.is_support_open(user_id):
        await message.reply("⚠️ مکالمه‌ی این کاربر بسته شده است.")
        return
    ok = await _send_to_user(bot, user_id, message)
    if not ok:
        await message.reply("⚠️ ارسال ناموفق بود؛ احتمالاً کاربر ربات را بلاک کرده است.")
        return
    await message.reply("✅ پاسخ برای کاربر ارسال شد.")


async def _send_media_to_admin(
    bot: Bot, admin_id: int, message: Message, tag: str
) -> int:
    """ارسال رسانه به ادمین با کپشن شامل نام و آیدی عددی کاربر."""
    caption = (message.caption or "").strip()
    tag_line = tag
    if caption:
        room = max(0, 850 - len(tag_line))
        caption = (caption[:room] + "…") if len(caption) > room else caption
        caption = f"{esc(caption)}\n\n{tag_line}"
    else:
        caption = tag_line

    if message.photo:
        sent = await bot.send_photo(
            admin_id, message.photo[-1].file_id, caption=caption
        )
    elif message.video:
        sent = await bot.send_video(admin_id, message.video.file_id, caption=caption)
    elif message.document:
        sent = await bot.send_document(
            admin_id, message.document.file_id, caption=caption
        )
    elif message.animation:
        sent = await bot.send_animation(
            admin_id, message.animation.file_id, caption=caption
        )
    elif message.audio:
        sent = await bot.send_audio(admin_id, message.audio.file_id, caption=caption)
    else:
        sent = await bot.copy_message(admin_id, message.chat.id, message.message_id)
        await bot.send_message(admin_id, tag_line)
    return sent.message_id


@router.message(SupportActive())
async def on_support_message(message: Message, bot: Bot, db_user) -> None:
    user_id = message.from_user.id
    if not _limiter.allow(user_id):
        if _warn_limiter.allow(user_id):
            await message.answer(
                "⏳ کمی آرام‌تر! پیام‌های شما خیلی سریع ارسال می‌شه.\n"
                "لطفاً چند لحظه صبر کن."
            )
        return

    header_needed = await repo.support_needs_header(user_id)
    tag = user_tag(
        user_id,
        (db_user and db_user["first_name"]) or message.from_user.first_name or "",
        (db_user and db_user["username"]) or message.from_user.username,
    )

    delivered = 0
    for admin_id in settings.admin_ids:
        try:
            if message.text:
                body = f"{esc(message.text[:3500])}\n\n{tag}"
                sent = await bot.send_message(admin_id, body)
            else:
                if header_needed:
                    await bot.send_message(
                        admin_id,
                        f"🎧 <b>پیام پشتیبانی</b> — {_media_label(message)}\n"
                        f"🗓 {jalali()}",
                        reply_markup=kb.support_admin_close(user_id),
                    )
                sent = await _send_media_to_admin(bot, admin_id, message, tag)
            await repo.add_support_link(user_id, admin_id, sent.message_id)
            delivered += 1
        except Exception as exc:
            log.warning("ارسال پیام پشتیبانی به ادمین %s ناموفق: %s", admin_id, exc)

    if delivered:
        await repo.touch_support(user_id)
    else:
        await message.answer(
            "⚠️ ارسال پیام به پشتیبانی ناموفق بود. لطفاً کمی بعد دوباره تلاش کن."
        )


@router.callback_query(F.data == "sup:end")
async def cb_end(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user_id = callback.from_user.id
    closed = await repo.close_support(user_id)
    if not closed:
        await safe_answer(callback, "مکالمه‌ای باز نیست.", alert=True)
        return
    await safe_answer(callback, "مکالمه بسته شد")
    await send_screen(
        callback,
        "🔚 <b>مکالمه بسته شد</b>\n\n"
        "هر زمان لازم بود از منوی «پشتیبانی» دوباره مکالمه رو باز کن 🙏",
        kb.main_menu_inline(settings.is_admin(user_id)),
    )
    await notify_admins(
        callback.bot,
        "🔚 کاربر مکالمه‌ی پشتیبانی را بست.\n"
        f"{user_tag(user_id, callback.from_user.first_name or '')}",
    )


@router.callback_query(F.data.startswith("sup:close:"), IsAdmin())
async def cb_admin_close(callback: CallbackQuery, bot: Bot) -> None:
    try:
        user_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback, "کاربر نامعتبر", alert=True)
        return
    closed = await repo.close_support(user_id)
    if not closed:
        await safe_answer(callback, "این مکالمه از قبل بسته شده.", alert=True)
        return
    await safe_answer(callback, "مکالمه بسته شد")
    try:
        await callback.bot.send_message(
            user_id,
            "🔚 مکالمه‌ی پشتیبانی توسط تیم پشتیبانی بسته شد.\n"
            "هر زمان نیاز بود دوباره از منوی «پشتیبانی» شروع کن 🙏",
            reply_markup=kb.main_menu_inline(settings.is_admin(user_id)),
        )
    except Exception as exc:
        log.warning("اطلاع بستن مکالمه به %s نرسید: %s", user_id, exc)
    await notify_admins(
        bot,
        f"🔚 مکالمه‌ی کاربر <code>{user_id}</code> توسط "
        f"{user_tag(callback.from_user.id, callback.from_user.first_name or '')} بسته شد.",
    )
