"""افزایش موجودی: کارت به کارت + ارسال رسید."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import keyboards as kb
from app import repo
from app.config import settings
from app.states import Topup
from app.utils import (
    esc,
    jalali,
    message_has_content,
    money,
    parse_amount,
    receipt_descriptor,
    safe_answer,
    send_screen,
    user_tag,
)

log = logging.getLogger(__name__)

router = Router(name="topup")
router.message.filter(F.chat.type == "private")

MAX_PENDING = 3


async def open_topup(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user = await repo.get_user(event.from_user.id)
    balance = int(user["balance"]) if user else 0
    card_number = await repo.get_setting("card_number")
    card_line = (
        f"🏦 کارت به کارت به شماره‌ی\n<code>{esc(card_number)}</code>"
        if card_number
        else "🏦 کارت به کارت (در حال تنظیم)"
    )
    text = (
        "💳 <b>افزایش موجودی</b>\n"
        "\n"
        f"💰 موجودی فعلی: <b>{money(balance)}</b>\n"
        "\n"
        "روش شارژ رو انتخاب کن:\n"
        f"{card_line}\n"
        "🌐 درگاه پرداخت: <i>به‌زودی</i>"
    )
    await send_screen(event, text, kb.topup_options())


@router.callback_query(F.data == "topup:gateway")
async def cb_gateway(callback: CallbackQuery) -> None:
    await safe_answer(
        callback,
        "🌐 درگاه پرداخت آنلاین به‌زودی فعال می‌شود.\n"
        "فعلاً از کارت به کارت استفاده کن.",
        alert=True,
    )


@router.callback_query(F.data == "topup:card")
async def cb_card(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Topup.amount)
    await send_screen(
        callback,
        "💳 <b>شارژ کارت به کارت</b>\n"
        "\n"
        f"مبلغ مورد نظرت رو به <b>تومان</b> بفرست.\n"
        f"🔹 حداقل: <b>{money(settings.min_topup)}</b>\n"
        f"🔹 حداکثر: <b>{money(settings.max_topup)}</b>\n"
        "\n"
        "<i>مثال: 500000 یا 500,000 یا 500 هزار</i>",
        kb.cancel("topup:cancel"),
    )
    await safe_answer(callback)


@router.message(Topup.amount)
async def on_amount(message: Message, state: FSMContext) -> None:
    amount = parse_amount(message.text or "")
    if amount is None:
        await message.answer(
            "❌ عدد معتبر نیست. مبلغ رو فقط با عدد بفرست.\n"
            "<i>مثال: 500000</i>",
            reply_markup=kb.cancel("topup:cancel"),
        )
        return
    if amount < settings.min_topup or amount > settings.max_topup:
        await message.answer(
            "⚠️ مبلغ باید بین "
            f"<b>{money(settings.min_topup)}</b> و "
            f"<b>{money(settings.max_topup)}</b> باشد.\n"
            "دوباره بفرست:",
            reply_markup=kb.cancel("topup:cancel"),
        )
        return

    card_number = await repo.get_setting("card_number")
    card_holder = await repo.get_setting("card_holder")
    if not card_number:
        await state.clear()
        await message.answer(
            "⚠️ پرداخت کارت به کارت در حال حاضر غیرفعال است.\n"
            "لطفاً از بخش پشتیبانی پیام بده تا راهنمایی بشی.",
            reply_markup=kb.back(),
        )
        return

    await state.update_data(amount=amount)
    rial = amount * 10
    text = (
        "💳 <b>پرداخت کارت به کارت</b>\n"
        "\n"
        f"💵 مبلغ: <b>{money(amount)}</b>\n"
        f"🧾 معادل ریالی: <b>{rial:,} ریال</b>\n"
        "\n"
        "🏦 شماره کارت:\n"
        f"<code>{esc(card_number)}</code>\n"
        f"👤 به نام: <b>{esc(card_holder or '—')}</b>\n"
        "\n"
        "⚠️ <b>فقط مبلغ دقیق</b> رو واریز کن و بعد دکمه‌ی «پرداخت کردم» رو بزن.\n"
        "🧾 رسید پرداخت (عکس یا متن) رو در مرحله‌ی بعد بفرست."
    )
    await message.answer(
        text, reply_markup=kb.payment_card(card_number, card_holder or "—", amount)
    )


@router.callback_query(F.data == "topup:paid")
async def cb_paid(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    amount = data.get("amount")
    if not amount:
        await safe_answer(
            callback, "⏳ جلسه منقضی شده؛ دوباره از «افزایش موجودی» شروع کن.", alert=True
        )
        return
    await state.set_state(Topup.receipt)
    await send_screen(
        callback,
        "🧾 <b>ارسال رسید</b>\n"
        "\n"
        f"مبلغ: <b>{money(int(amount))}</b>\n"
        "\n"
        "حالا رسید پرداخت رو بفرست — عکس، اسکرین‌شات، متن یا فایل.\n"
        "بعد از تایید پشتیبانی، کیف پولت شارژ می‌شه.",
        kb.cancel("topup:cancel"),
    )
    await safe_answer(callback)


@router.callback_query(F.data == "topup:cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user = await repo.get_user(callback.from_user.id)
    balance = int(user["balance"]) if user else 0
    await send_screen(
        callback,
        f"❌ شارژ لغو شد.\n\n💰 موجودی فعلی: <b>{money(balance)}</b>",
        kb.back(),
    )
    await safe_answer(callback)


async def _notify_receipt(
    bot: Bot, message: Message, payment_id: int, amount: int, user_id: int
) -> None:
    user = await repo.get_user(user_id)
    tag = user_tag(
        user_id,
        (user and user["first_name"]) or message.from_user.first_name or "",
        (user and user["username"]) or message.from_user.username,
    )
    header = (
        "💳 <b>رسید شارژ جدید</b>\n"
        "\n"
        f"🧾 شماره رسید: <code>#{payment_id}</code>\n"
        f"{tag}\n"
        f"💵 مبلغ: <b>{money(amount)}</b>\n"
        f"🗓 {jalali()}"
    )
    markup = kb.topup_review(payment_id)
    for admin_id in settings.admin_ids:
        try:
            await bot.copy_message(admin_id, message.chat.id, message.message_id)
        except Exception as exc:
            log.warning("کپی رسید برای ادمین %s ناموفق: %s", admin_id, exc)
        try:
            await bot.send_message(admin_id, header, reply_markup=markup)
        except Exception as exc:
            log.warning("ارسال هدر رسید برای ادمین %s ناموفق: %s", admin_id, exc)


@router.message(Topup.receipt)
async def on_receipt(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    amount = int(data.get("amount") or 0)
    if not amount:
        await state.clear()
        await message.answer(
            "⏳ جلسه منقضی شده؛ دوباره از «افزایش موجودی» شروع کن.",
            reply_markup=kb.back(),
        )
        return
    if not message_has_content(message):
        await message.answer(
            "🧾 لطفاً رسید رو به‌صورت عکس، فایل یا متن بفرست.",
            reply_markup=kb.cancel("topup:cancel"),
        )
        return

    pending = await repo.pending_topups_count(message.from_user.id)
    if pending >= MAX_PENDING:
        await message.answer(
            "⏳ چند رسید شما هنوز در حال بررسی است.\n"
            "لطفاً تا تعیین وضعیت رسیدهای قبلی صبر کن.",
            reply_markup=kb.back(),
        )
        await state.clear()
        return

    receipt_type, file_id, receipt_text = receipt_descriptor(message)
    payment_id = await repo.create_topup(
        message.from_user.id, amount, receipt_type, file_id, receipt_text
    )
    await state.clear()

    await message.answer(
        "✅ <b>رسید شما ارسال شد</b>\n"
        "\n"
        f"🧾 شماره رسید: <code>#{payment_id}</code>\n"
        f"💵 مبلغ: <b>{money(amount)}</b>\n"
        "⏳ بعد از تایید پشتیبانی، کیف پولت شارژ می‌شه و اطلاع می‌دیم.",
        reply_markup=kb.back(),
    )
    await _notify_receipt(bot, message, payment_id, amount, message.from_user.id)
