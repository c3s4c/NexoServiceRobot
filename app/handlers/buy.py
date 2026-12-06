"""فروشگاه: خرید سرویس از موجودی و تحویل آنی."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import keyboards as kb
from app import repo
from app.utils import (
    esc,
    jalali,
    money,
    notify_admins,
    safe_answer,
    send_screen,
    user_tag,
)

log = logging.getLogger(__name__)

router = Router(name="buy")
router.message.filter(F.chat.type == "private")


async def open_buy(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await repo.services_with_stock(active_only=True)
    if not services:
        await send_screen(
            event,
            "🛒 <b>فروشگاه</b>\n\nدر حال حاضر سرویسی برای فروش موجود نیست.\n"
            "کمی بعد دوباره سر بزن 🙏",
            kb.back(),
        )
        return
    await send_screen(
        event,
        "🛒 <b>فروشگاه سرویس‌ها</b>\n\n"
        "یکی از سرویس‌های زیر رو انتخاب کن:\n"
        "<i>تحویل همون لحظه از کیف پول انجام می‌شه.</i>",
        kb.buy_list(services),
    )


@router.callback_query(F.data.startswith("buy:svc:"))
async def cb_service(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback, "خطا در شناسه سرویس", alert=True)
        return

    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "این سرویس حذف شده است.", alert=True)
        return

    user = await repo.get_user(callback.from_user.id)
    balance = int(user["balance"]) if user else 0
    stock = await repo.service_stock_count(service_id)
    price = int(service["price"])

    stock_line = (
        f"📦 موجودی: <b>{stock} عدد</b>"
        if stock
        else "📦 موجودی: <b>ناموجود</b> ⛔"
    )
    text = (
        f"{service['emoji']} <b>{esc(service['name'])}</b>\n"
        f"\n"
        f"{esc(service['description']) or '—'}\n"
        f"💵 قیمت: <b>{money(price)}</b>\n"
        f"{stock_line}\n"
        f"💰 موجودی کیف پول شما: <b>{money(balance)}</b>\n"
    )
    if stock and balance < price:
        text += (
            f"\n⚠️ برای خرید، <b>{money(price - balance)}</b> دیگه باید "
            "کیف پولت رو شارژ کنی."
        )

    await send_screen(
        callback,
        text,
        kb.buy_confirm(
            service_id=service_id,
            enough_balance=balance >= price,
            has_stock=stock > 0,
        ),
    )
    await safe_answer(callback)


@router.callback_query(F.data.startswith("buy:do:"))
async def cb_buy(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback, "خطا در شناسه سرویس", alert=True)
        return

    user_id = callback.from_user.id
    status, data = await repo.purchase(user_id, service_id)

    if status == "ok":
        service = data["service"]
        await safe_answer(callback, "✅ خرید با موفقیت انجام شد")
        summary = (
            "✅ <b>خرید موفق</b>\n\n"
            f"{service['emoji']} سرویس: <b>{esc(service['name'])}</b>\n"
            f"🧾 شماره سفارش: <code>{data['order_id']}</code>\n"
            f"💵 مبلغ: <b>{money(service['price'])}</b>\n"
            f"📅 {jalali(data['created_at'])}\n"
            f"💰 موجودی باقی‌مانده: <b>{money(data['balance'])}</b>"
        )
        try:
            await callback.message.edit_text(summary, reply_markup=kb.back())
        except Exception:
            await callback.message.answer(summary, reply_markup=kb.back())

        delivery = (
            "🎁 <b>مشخصات سرویس خریداری‌شده</b>\n\n"
            f"{service['emoji']} <b>{esc(service['name'])}</b>\n"
            f"🧾 سفارش: <code>{data['order_id']}</code>\n\n"
            f"<code>{esc(data['content'])}</code>\n\n"
            "⚠️ این اطلاعات فقط برای شماست؛ در اختیار دیگران قرار نده.\n"
            "🎧 در صورت مشکل با پشتیبانی در تماس باش."
        )
        await callback.message.answer(delivery)

        user = await repo.get_user(user_id)
        tag = user_tag(
            user_id,
            (user and user["first_name"]) or callback.from_user.first_name or "",
            (user and user["username"]) or callback.from_user.username,
        )
        note = (
            "🛒 <b>فروش جدید</b>\n\n"
            f"{tag}\n"
            f"{service['emoji']} سرویس: <b>{esc(service['name'])}</b>\n"
            f"💵 مبلغ: <b>{money(service['price'])}</b>\n"
            f"📦 موجودی باقی‌مانده: <b>{data['stock_left']}</b>\n"
            f"🧾 سفارش: <code>{data['order_id']}</code>"
        )
        await notify_admins(callback.bot, note)
        if data["stock_left"] == 0:
            await notify_admins(
                callback.bot,
                f"⛔️ <b>موجودی تمام شد!</b>\n\n"
                f"{service['emoji']} سرویس <b>{esc(service['name'])}</b> "
                "دیگر موجودی ندارد.\n"
                "از پنل مدیریت موجودی اضافه کنید.",
            )
        return

    if status == "low_balance":
        service = data["service"]
        await safe_answer(callback, "💰 موجودی کیف پول کافی نیست", alert=True)
        text = (
            f"⚠️ موجودی کیف پول شما برای خرید "
            f"<b>{esc(service['name'])}</b> کافی نیست.\n\n"
            f"💵 قیمت: <b>{money(service['price'])}</b>\n"
            f"💰 موجودی شما: <b>{money(data['balance'])}</b>"
        )
        await send_screen(callback, text, kb.buy_confirm(service_id, False, True))
        return

    if status == "no_stock":
        service = data.get("service") or {}
        await safe_answer(callback, "⛔️ این سرویس فعلاً موجود نیست", alert=True)
        await notify_admins(
            callback.bot,
            "⛔️ یک کاربر قصد خرید سرویس ناموجود را داشت:\n"
            f"{service.get('emoji', '🛒')} <b>{esc(service.get('name', '—'))}</b>",
        )
        await send_screen(
            callback,
            "⛔️ این سرویس در حال حاضر موجود نیست.\n"
            "موجودی به‌زودی شارژ می‌شه؛ کمی بعد دوباره تلاش کن.",
            kb.back(),
        )
        return

    await safe_answer(callback, "سرویس در دسترس نیست.", alert=True)
