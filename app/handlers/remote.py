"""خدمات ریموت: ثبت درخواست، تایید/رد ادمین و پرداخت از کیف پول."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import keyboards as kb
from app import repo, texts
from app.config import settings
from app.states import Remote
from app.utils import (
    esc,
    jalali,
    message_has_content,
    money,
    notify_admins,
    safe_answer,
    send_screen,
    user_link_for_admin,
    user_tag,
    working_hours,
)

log = logging.getLogger(__name__)

router = Router(name="remote")
router.message.filter(F.chat.type == "private")


def _closed_text(reason: str) -> str:
    return (
        "🖥 <b>خدمات ریموت</b>\n"
        "\n"
        f"⛔️ {reason}\n"
        "\n"
        f"{texts.working_hours_note()}\n"
        "\n"
        "در ساعات کاری دوباره از همین بخش درخواستت رو ثبت کن 🙏"
    )


async def open_remote(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    ok, reason = working_hours()
    if not ok:
        await send_screen(event, _closed_text(reason), kb.back())
        return
    await send_screen(
        event,
        "🖥 <b>خدمات ریموت</b>\n"
        "\n"
        "نصب و فلش، آنلاک، رفع مشکل نرم‌افزاری، بازیابی اطلاعات و…\n"
        "\n"
        f"{texts.working_hours_note()}\n"
        "\n"
        "مشکلت رو با جزئیات بنویس تا تیم بررسی کنه و هزینه رو اعلام کنه.",
        kb.remote_intro(),
    )


@router.callback_query(F.data == "remote:new")
async def cb_new(callback: CallbackQuery, state: FSMContext) -> None:
    ok, reason = working_hours()
    if not ok:
        await safe_answer(callback, f"⛔️ {reason}", alert=True)
        return
    await state.set_state(Remote.description)
    await send_screen(
        callback,
        "📝 <b>ثبت درخواست ریموت</b>\n"
        "\n"
        "مشکل یا خدمت مورد نظرت رو کامل توضیح بده.\n"
        "می‌تونی عکس یا فایل هم بفرستی.\n"
        "\n"
        "🔹 مدل گوشی، نسخه‌ی سیستم و توضیح دقیق خیلی کمک می‌کنه.",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Remote.description)
async def on_description(message: Message, state: FSMContext, bot: Bot) -> None:
    description = (message.text or message.caption or "").strip()
    if not description and not message_has_content(message):
        await message.answer(
            "📝 لطفاً مشکلت رو با متن توضیح بده یا عکس/فایل بفرست.",
            reply_markup=kb.cancel(),
        )
        return
    if not description:
        description = "[پیوست بدون توضیح]"

    request_id = await repo.create_remote(message.from_user.id, description[:3500])
    await state.clear()

    await message.answer(
        "✅ <b>درخواست شما ثبت شد</b>\n"
        "\n"
        f"🔢 شماره درخواست: <code>#{request_id}</code>\n"
        "⏳ تیم ما در ساعات کاری بررسی می‌کنه و نتیجه (تایید با مبلغ یا رد با دلیل) "
        "رو همین‌جا بهت اطلاع می‌دیم.",
        reply_markup=kb.back(),
    )

    user = await repo.get_user(message.from_user.id)
    tag = user_tag(
        message.from_user.id,
        (user and user["first_name"]) or message.from_user.first_name or "",
        (user and user["username"]) or message.from_user.username,
    )
    header = (
        "🖥 <b>درخواست ریموت جدید</b>\n"
        "\n"
        f"🔢 شماره: <code>#{request_id}</code>\n"
        f"{tag}\n"
        f"🗓 {jalali()}\n"
        "\n"
        f"💬 <b>توضیح:</b>\n{esc(description[:3000])}"
    )
    for admin_id in settings.admin_ids:
        try:
            if not message.text:
                await bot.copy_message(admin_id, message.chat.id, message.message_id)
            await bot.send_message(admin_id, header, reply_markup=kb.remote_review(request_id))
        except Exception as exc:
            log.warning("ارسال درخواست ریموت برای ادمین %s ناموفق: %s", admin_id, exc)


@router.callback_query(F.data.startswith("rr:pay:"))
async def cb_pay(callback: CallbackQuery) -> None:
    try:
        request_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback, "درخواست نامعتبر است.", alert=True)
        return

    status, data = await repo.pay_remote(request_id, callback.from_user.id)
    if status == "ok":
        await safe_answer(callback, "✅ پرداخت انجام شد")
        admin_value = await repo.get_setting("remote_admin", "@NexoSupport")
        admin_text, admin_url = user_link_for_admin(admin_value)
        text = (
            "✅ <b>پرداخت انجام شد</b>\n"
            "\n"
            f"🔢 درخواست: <code>#{request_id}</code>\n"
            f"💵 مبلغ پرداخت‌شده: <b>{money(data['price'])}</b>\n"
            f"💰 موجودی جدید: <b>{money(data['balance'])}</b>\n"
            "\n"
            "برای ادامه‌ی کار با ادمین در ارتباط باش:\n"
            f"👨‍💻 <b>{esc(admin_text)}</b>\n"
            "\n"
            "🔹 شماره درخواستت رو برای ادمین بفرست."
        )
        markup = (
            kb.admin_contact(admin_text, admin_url) if admin_url else kb.back()
        )
        try:
            await callback.message.edit_text(text, reply_markup=markup)
        except Exception:
            await callback.message.answer(text, reply_markup=markup)
        await notify_admins(
            callback.bot,
            "💰 <b>پرداخت درخواست ریموت</b>\n\n"
            f"🔢 درخواست: <code>#{request_id}</code>\n"
            f"👤 {user_tag(callback.from_user.id, callback.from_user.first_name or '')}\n"
            f"💵 مبلغ: <b>{money(data['price'])}</b>",
        )
        return

    if status == "low_balance":
        await safe_answer(callback, "💰 موجودی کافی نیست", alert=True)
        await send_screen(
            callback,
            "⚠️ موجودی کیف پولت برای این پرداخت کافی نیست.\n\n"
            f"💵 مبلغ: <b>{money(data.get('price', 0))}</b>\n"
            f"💰 موجودی: <b>{money(data.get('balance', 0))}</b>",
            kb.remote_user_actions(
                request_id,
                int(data.get("price", 0)),
                int(data.get("balance", 0)),
            ),
        )
        return

    if status == "paid":
        await safe_answer(callback, "این درخواست قبلاً پرداخت شده است.", alert=True)
        return

    await safe_answer(callback, "این درخواست قابل پرداخت نیست.", alert=True)


@router.callback_query(F.data.startswith("rr:cancel:"))
async def cb_cancel(callback: CallbackQuery) -> None:
    try:
        request_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    done = await repo.cancel_remote(request_id, callback.from_user.id)
    if not done:
        await safe_answer(callback, "این درخواست قابل لغو نیست.", alert=True)
        return
    await safe_answer(callback, "درخواست لغو شد")
    await send_screen(
        callback,
        f"❌ درخواست <code>#{request_id}</code> لغو شد.",
        kb.back(),
    )
    await notify_admins(
        callback.bot,
        f"❌ کاربر درخواست ریموت <code>#{request_id}</code> را لغو کرد.\n"
        f"👤 {user_tag(callback.from_user.id, callback.from_user.first_name or '')}",
    )
