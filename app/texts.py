"""متن‌های ربات."""

from __future__ import annotations

from app.config import settings
from app.utils import esc, fa, money


def welcome(name: str) -> str:
    return (
        f"👋 سلام <b>{esc(name)}</b> عزیز!\n"
        f"به <b>{settings.brand}</b> خوش آمدی 🚀\n"
        f"<i>زیرمجموعه‌ی <b>{settings.parent_brand}</b></i>\n"
        "\n"
        "اینجا خدمات نرم‌افزاری موبایل ارائه می‌شه:\n"
        "📧 خرید اکانت جیمیل\n"
        "🍎 خرید اپل ایدی\n"
        "🖥 خدمات ریموت (نصب، فلش، آنلاک و…)\n"
        "💳 شارژ کیف پول و تحویل آنی\n"
        "\n"
        "برای شروع یکی از گزینه‌های زیر رو انتخاب کن 👇"
    )


HELP = (
    "❓ <b>راهنمای استفاده</b>\n"
    "\n"
    "🛒 <b>خرید سرویس</b>\n"
    "سرویس مورد نظر رو انتخاب کن؛ اگه موجودی کیف پولت کافی باشه، مشخصات همون لحظه تحویل داده می‌شه.\n"
    "\n"
    "💳 <b>افزایش موجودی</b>\n"
    "کارت به کارت: مبلغ رو وارد کن، واریز کن و رسید رو بفرست. بعد از تایید پشتیبانی، کیف پول شارژ می‌شه.\n"
    "\n"
    "🖥 <b>خدمات ریموت</b>\n"
    "ساعات کاری: شنبه تا پنجشنبه ۹ تا ۱۳ و ۱۵ تا ۲۰ — جمعه تعطیل.\n"
    "مشکلت رو بفرست، تیم بررسی می‌کنه و هزینه رو اعلام می‌کنه.\n"
    "\n"
    "🎧 <b>پشتیبانی</b>\n"
    "مکالمه رو باز کن و هر چیزی (متن، عکس، ویدیو، فایل…) بفرست. برای بستن مکالمه دکمه‌ی «اتمام مکالمه» رو بزن.\n"
    "\n"
    "👤 <b>پروفایل من</b>\n"
    "موجودی، سرویس‌های خریداری‌شده و سابقه‌ی تراکنش‌ها.\n"
    "\n"
    f"⚠️ خرید فقط از کیف پول انجام می‌شه، پس اول موجودی رو شارژ کن.\n"
    f"📌 پشتیبانی: {esc(settings.parent_brand)}"
)


def profile_header(
    name: str,
    user_id: int,
    username: str | None,
    balance: int,
    joined: str,
    orders_count: int,
    total_spent: int,
) -> str:
    username_line = f"@{esc(username)}" if username else "—"
    return (
        "👤 <b>پروفایل من</b>\n"
        f"\n"
        f"🧑 نام: <b>{esc(name)}</b>\n"
        f"🆔 آیدی عددی: <code>{user_id}</code>\n"
        f"🔗 یوزرنیم: {username_line}\n"
        f"💰 موجودی کیف پول: <b>{money(balance)}</b>\n"
        f"📅 تاریخ عضویت: {joined}\n"
        f"🧾 تعداد خرید: <b>{fa(orders_count)}</b>\n"
        f"💸 مجموع خرید: <b>{money(total_spent)}</b>\n"
    )


def working_hours_note() -> str:
    return "🕘 شنبه تا پنجشنبه: ۹ تا ۱۳ و ۱۵ تا ۲۰\n🚫 جمعه‌ها: تعطیل"
