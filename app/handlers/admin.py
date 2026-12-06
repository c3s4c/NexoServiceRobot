"""پنل مدیریت: سرویس‌ها، موجودی، آمار، پیام‌ها، کاربران و تنظیمات."""

from __future__ import annotations

import asyncio
import logging
import math

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import keyboards as kb
from app import repo
from app.backup import send_backup
from app.config import settings
from app.filters import IsAdmin
from app.states import Admin
from app.utils import (
    esc,
    fa,
    jalali,
    money,
    notify_admins,
    parse_amount,
    safe_answer,
    send_screen,
    short,
    user_link_for_admin,
    user_tag,
)

log = logging.getLogger(__name__)

router = Router(name="admin")
router.message.filter(IsAdmin(), F.chat.type == "private")
router.callback_query.filter(IsAdmin())

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


# ------------------------------------------------------------------ panel


async def panel_text() -> str:
    s = await repo.stats()
    return (
        f"🛠 <b>پنل مدیریت {settings.brand}</b>\n"
        "\n"
        f"👥 کاربران: <b>{fa(s['users_total'])}</b> "
        f"(امروز {fa(s['users_today'])})\n"
        f"🛒 فروش کل: <b>{money(s['orders_income'])}</b> "
        f"در {fa(s['orders_total'])} سفارش\n"
        f"📅 فروش امروز: <b>{money(s['orders_today_income'])}</b> "
        f"({fa(s['orders_today'])} سفارش)\n"
        f"💳 شارژ تاییدشده: <b>{money(s['topups_total'])}</b>\n"
        f"⏳ رسید در انتظار: <b>{fa(s['topups_pending'])}</b>\n"
        f"🖥 درخواست ریموت در انتظار: <b>{fa(s['remote_pending'])}</b>\n"
        f"🎧 مکالمات باز: <b>{fa(s['support_open'])}</b>"
    )


async def show_panel(event: Message | CallbackQuery) -> None:
    await send_screen(event, await panel_text(), kb.admin_panel())


@router.message(Command("settings", "admin", "panel"))
async def cmd_settings(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(await panel_text(), reply_markup=kb.admin_panel())


@router.callback_query(F.data == "adm:home")
async def cb_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_panel(callback)
    await safe_answer(callback)


@router.callback_query(F.data == "adm:close")
async def cb_close(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        callback,
        "✅ پنل بسته شد. برای باز کردن دوباره /settings رو بفرست.",
        kb.back(),
    )
    await safe_answer(callback)


# --------------------------------------------------------------- services


def _service_text(service, stock: int, sold: int) -> str:
    status = "🟢 فعال" if service["is_active"] else "⛔️ غیرفعال"
    return (
        f"🧰 <b>{service['emoji']} {esc(service['name'])}</b>\n"
        "\n"
        f"🆔 شناسه: <code>{service['id']}</code>\n"
        f"💵 قیمت: <b>{money(service['price'])}</b>\n"
        f"📦 موجودی قابل فروش: <b>{fa(stock)}</b>\n"
        f"📤 فروش رفته: <b>{fa(sold)}</b>\n"
        f"📝 {esc(service['description']) or '—'}\n"
        f"وضعیت: {status}"
    )


async def show_services(event: Message | CallbackQuery) -> None:
    services = await repo.services_with_stock(active_only=False)
    text = (
        "🧰 <b>مدیریت سرویس‌ها</b>\n\n"
        "یک سرویس رو انتخاب کن یا سرویس جدید اضافه کن:"
        if services
        else "🧰 <b>مدیریت سرویس‌ها</b>\n\nهنوز سرویسی ساخته نشده."
    )
    await send_screen(event, text, kb.admin_services(services))


async def show_service(event: Message | CallbackQuery, service_id: int) -> bool:
    service = await repo.get_service(service_id)
    if service is None:
        return False
    stock = await repo.service_stock_count(service_id)
    sold = await repo.service_sold_count(service_id)
    await send_screen(
        event,
        _service_text(service, stock, sold),
        kb.service_detail(service_id, bool(service["is_active"])),
    )
    return True


@router.callback_query(F.data == "adm:services")
async def cb_services(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_services(callback)
    await safe_answer(callback)


@router.callback_query(F.data == "svc:add")
async def cb_add_service(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.service_name)
    await send_screen(
        callback,
        "➕ <b>سرویس جدید</b>\n\n"
        "نام سرویس رو بفرست.\n"
        "<i>مثال: جیمیل / اپل ایدی / اکانت اسپاتیفای</i>",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.service_name)
async def on_service_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not (2 <= len(name) <= 40):
        await message.answer(
            "❌ نام باید بین ۲ تا ۴۰ کاراکتر باشد.", reply_markup=kb.cancel()
        )
        return
    await state.update_data(name=name)
    await state.set_state(Admin.service_price)
    await message.answer(
        f"💵 قیمت سرویس «{esc(name)}» رو به تومان بفرست:",
        reply_markup=kb.cancel(),
    )


@router.message(Admin.service_price)
async def on_service_price(message: Message, state: FSMContext) -> None:
    price = parse_amount(message.text or "")
    if not price or price < 1000:
        await message.answer(
            "❌ قیمت نامعتبر است. حداقل ۱,۰۰۰ تومان.\nمثال: 150000",
            reply_markup=kb.cancel(),
        )
        return
    data = await state.get_data()
    name = data.get("name") or "سرویس"
    service_id = await repo.create_service(name=name, price=price)
    await state.clear()
    await message.answer(f"✅ سرویس «{esc(name)}» ساخته شد.")
    await show_service(message, service_id)


@router.callback_query(F.data.startswith("svc:stock:"))
async def cb_stock_add(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await state.set_state(Admin.stock_add)
    await state.update_data(service_id=service_id)
    await send_screen(
        callback,
        f"➕ <b>افزودن موجودی به {esc(service['name'])}</b>\n\n"
        "محتوا رو بفرست. <b>هر خط = یک آیتم مستقل</b>.\n"
        "<i>مثال:</i>\n"
        "<code>mail1@gmail.com:pass1</code>\n"
        "<code>mail2@gmail.com:pass2</code>",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.stock_add)
async def on_stock_add(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    service_id = int(data.get("service_id") or 0)
    service = await repo.get_service(service_id) if service_id else None
    if service is None:
        await state.clear()
        await message.answer("❌ سرویس یافت نشد.", reply_markup=kb.back("adm:services"))
        return

    lines = [
        line.strip()
        for line in (message.text or "").splitlines()
        if line.strip()
    ]
    if not lines:
        await message.answer(
            "❌ متنی دریافت نشد. هر خط یک آیتم است.", reply_markup=kb.cancel()
        )
        return
    added = await repo.add_stock(service_id, lines)
    await state.clear()
    stock = await repo.service_stock_count(service_id)
    await message.answer(
        f"✅ <b>{fa(added)}</b> آیتم به «{esc(service['name'])}» اضافه شد.\n"
        f"📦 موجودی فعلی: <b>{fa(stock)}</b>"
    )
    await show_service(message, service_id)


@router.callback_query(F.data.startswith("svc:price:"))
async def cb_price_edit(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await state.set_state(Admin.service_price_edit)
    await state.update_data(service_id=service_id)
    await send_screen(
        callback,
        f"💵 قیمت فعلی «{esc(service['name'])}»: <b>{money(service['price'])}</b>\n"
        "قیمت جدید رو به تومان بفرست:",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.service_price_edit)
async def on_price_edit(message: Message, state: FSMContext) -> None:
    price = parse_amount(message.text or "")
    if not price or price < 1000:
        await message.answer("❌ قیمت نامعتبر است.", reply_markup=kb.cancel())
        return
    data = await state.get_data()
    service_id = int(data.get("service_id") or 0)
    await state.clear()
    await repo.update_service(service_id, price=price)
    await message.answer(f"✅ قیمت به <b>{money(price)}</b> تغییر کرد.")
    await show_service(message, service_id)


@router.callback_query(F.data.startswith("svc:name:"))
async def cb_rename(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await state.set_state(Admin.service_rename)
    await state.update_data(service_id=service_id)
    await send_screen(
        callback,
        f"✏️ نام فعلی: <b>{esc(service['name'])}</b>\nنام جدید رو بفرست:",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.service_rename)
async def on_rename(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not (2 <= len(name) <= 40):
        await message.answer("❌ نام باید بین ۲ تا ۴۰ کاراکتر باشد.", reply_markup=kb.cancel())
        return
    data = await state.get_data()
    service_id = int(data.get("service_id") or 0)
    await state.clear()
    await repo.update_service(service_id, name=name)
    await message.answer(f"✅ نام به «{esc(name)}» تغییر کرد.")
    await show_service(message, service_id)


@router.callback_query(F.data.startswith("svc:toggle:"))
async def cb_toggle(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await repo.update_service(service_id, is_active=not service["is_active"])
    await show_service(callback, service_id)
    await safe_answer(callback, "وضعیت تغییر کرد")


@router.callback_query(F.data.startswith("svc:items:"))
async def cb_items(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    try:
        service_id = int(parts[2])
        page = int(parts[3])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    await _render_items(callback, service_id, page)
    await safe_answer(callback)


async def _render_items(
    event: Message | CallbackQuery, service_id: int, page: int
) -> None:
    service = await repo.get_service(service_id)
    if service is None:
        if isinstance(event, CallbackQuery):
            await safe_answer(event, "سرویس یافت نشد", alert=True)
        else:
            await event.answer("❌ سرویس یافت نشد.")
        return

    per_page = 8
    total = await repo.service_stock_count(service_id)
    pages = max(1, math.ceil(total / per_page))
    page = min(max(1, page), pages)
    items, _ = await repo.stock_items_page(
        service_id, (page - 1) * per_page, per_page
    )
    lines = [
        f"{idx + 1}. <code>{esc(short(item['content'], 70))}</code>"
        for idx, item in enumerate(items)
    ]
    text = (
        f"📦 <b>موجودی‌های {esc(service['name'])}</b>\n\n"
        f"🔢 تعداد قابل فروش: <b>{fa(total)}</b>\n"
        f"📄 صفحه {fa(page)} از {fa(pages)}\n\n"
        + ("\n".join(lines) if lines else "— خالی —")
    )
    await send_screen(event, text, kb.stock_items(service_id, items, page, pages))


@router.callback_query(F.data.startswith("stk:del:"))
async def cb_item_delete(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    try:
        item_id = int(parts[2])
        service_id = int(parts[3])
        page = int(parts[4])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    deleted = await repo.delete_stock_item(item_id)
    if not deleted:
        await safe_answer(callback, "این آیتم فروش رفته یا حذف شده.", alert=True)
        return
    await safe_answer(callback, "حذف شد")
    await _render_items(callback, service_id, page)


@router.callback_query(F.data.startswith("svc:del:"))
async def cb_service_delete(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    if service is None:
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await send_screen(
        callback,
        f"🗑 <b>حذف سرویس {esc(service['name'])}</b>\n\n"
        "⚠️ تمام موجودی فروش‌نرفته‌ی این سرویس هم حذف می‌شه.\n"
        "سابقه‌ی سفارش‌های قبلی حفظ می‌شه.\n\n"
        "مطمئنی؟",
        kb.service_delete_confirm(service_id),
    )
    await safe_answer(callback)


@router.callback_query(F.data.startswith("svc:delok:"))
async def cb_service_delete_ok(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    service = await repo.get_service(service_id)
    await repo.delete_service(service_id)
    await safe_answer(callback, "سرویس حذف شد")
    await show_services(callback)
    if service:
        log.info("سرویس %s توسط %s حذف شد", service["name"], callback.from_user.id)


@router.callback_query(F.data.regexp(r"^svc:\d+$"))
async def cb_service_detail(callback: CallbackQuery) -> None:
    try:
        service_id = int((callback.data or "").split(":")[1])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    if not await show_service(callback, service_id):
        await safe_answer(callback, "سرویس یافت نشد", alert=True)
        return
    await safe_answer(callback)


# ------------------------------------------------------------------ stats


@router.callback_query(F.data == "adm:stats")
async def cb_stats(callback: CallbackQuery) -> None:
    s = await repo.stats()
    services = await repo.services_with_stock(active_only=False)
    stock_lines = "\n".join(
        f"• {svc['emoji']} {esc(svc['name'])}: "
        f"{fa(svc['stock'])} عدد — {money(svc['price'])}"
        for svc in services
    )
    text = (
        "📊 <b>آمار و فروش</b>\n"
        "\n"
        f"👥 کاربران: <b>{fa(s['users_total'])}</b> "
        f"(امروز {fa(s['users_today'])})\n"
        f"🛒 تعداد سفارش: <b>{fa(s['orders_total'])}</b>\n"
        f"💵 درآمد فروش: <b>{money(s['orders_income'])}</b>\n"
        f"📅 فروش امروز: <b>{money(s['orders_today_income'])}</b> "
        f"({fa(s['orders_today'])} سفارش)\n"
        f"💳 مجموع شارژ: <b>{money(s['topups_total'])}</b>\n"
        f"⏳ رسید در انتظار: <b>{fa(s['topups_pending'])}</b>\n"
        f"🖥 ریموت در انتظار: <b>{fa(s['remote_pending'])}</b>\n"
        f"⌛️ ریموت منتظر پرداخت: <b>{fa(s['remote_waiting'])}</b>\n"
        f"🎧 مکالمات باز: <b>{fa(s['support_open'])}</b>\n"
        f"💰 مجموع کیف پول کاربران: <b>{money(s['wallet_total'])}</b>\n"
        "\n"
        f"📦 <b>موجودی سرویس‌ها</b>\n{stock_lines or '—'}"
    )
    await send_screen(callback, text, kb.back("adm:home"))
    await safe_answer(callback)


# ---------------------------------------------------------------- balance


@router.callback_query(F.data == "adm:balance")
async def cb_balance(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.balance_uid)
    await send_screen(
        callback,
        "💰 <b>مدیریت موجودی کاربر</b>\n\n"
        "آیدی عددی کاربر رو بفرست تا موجودی‌اش رو ببینی یا تغییر بدی:",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.balance_uid)
async def on_balance_uid(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("❌ آیدی عددی معتبر نیست.", reply_markup=kb.cancel())
        return
    user_id = int(raw)
    user = await repo.get_user(user_id)
    if user is None:
        await message.answer("❌ کاربری با این آیدی پیدا نشد.", reply_markup=kb.cancel())
        return
    await state.clear()
    await message.answer(
        f"{user_tag(user_id, user['first_name'] or '', user['username'])}\n"
        f"💰 موجودی: <b>{money(user['balance'])}</b>",
        reply_markup=kb.user_admin_card(user_id, bool(user["is_blocked"])),
    )


@router.callback_query(F.data.regexp(r"^bal:(add|sub):\d+$"))
async def cb_balance_action(callback: CallbackQuery, state: FSMContext) -> None:
    _, action, raw_uid = (callback.data or "").split(":")
    user_id = int(raw_uid)
    user = await repo.get_user(user_id)
    if user is None:
        await safe_answer(callback, "کاربر یافت نشد", alert=True)
        return
    await state.set_state(Admin.balance_amount)
    await state.update_data(uid=user_id, sign=1 if action == "add" else -1)
    await send_screen(
        callback,
        f"💰 موجودی فعلی <code>{user_id}</code>: <b>{money(user['balance'])}</b>\n\n"
        f"مبلغ برای {'افزایش' if action == 'add' else 'کاهش'} رو به تومان بفرست:",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.balance_amount)
async def on_balance_amount(message: Message, state: FSMContext) -> None:
    amount = parse_amount(message.text or "")
    if not amount:
        await message.answer("❌ مبلغ نامعتبر است.", reply_markup=kb.cancel())
        return
    data = await state.get_data()
    user_id = int(data.get("uid") or 0)
    sign = int(data.get("sign") or 1)
    status, balance = await repo.adjust_balance(user_id, sign * amount, message.from_user.id)
    await state.clear()
    if status == "not_found":
        await message.answer("❌ کاربر یافت نشد.", reply_markup=kb.back("adm:home"))
        return
    if status == "negative":
        await message.answer(
            f"⚠️ موجودی کاربر کافی نیست. موجودی فعلی: <b>{money(balance)}</b>",
            reply_markup=kb.cancel(),
        )
        return

    verb = "افزایش" if sign > 0 else "کاهش"
    await message.answer(
        f"✅ موجودی کاربر <code>{user_id}</code> {verb} یافت.\n"
        f"💰 موجودی جدید: <b>{money(balance)}</b>",
        reply_markup=kb.balance_result(user_id),
    )
    try:
        await message.bot.send_message(
            user_id,
            f"💰 موجودی کیف پول شما توسط پشتیبانی {verb} یافت.\n"
            f"💵 مبلغ: <b>{money(amount)}</b>\n"
            f"💰 موجودی جدید: <b>{money(balance)}</b>",
        )
    except Exception as exc:
        log.warning("اطلاع تغییر موجودی به %s نرسید: %s", user_id, exc)


# -------------------------------------------------------------- broadcast


@router.callback_query(F.data == "adm:broadcast")
async def cb_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.broadcast)
    await send_screen(
        callback,
        "📢 <b>پیام همگانی</b>\n\n"
        "پیام مورد نظر (متن، عکس، ویدیو، فایل…) رو بفرست.\n"
        "بعد از پیش‌نمایش، تایید یا لغو می‌کنی.",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.broadcast)
async def on_broadcast_content(message: Message, state: FSMContext) -> None:
    if message.text and message.text.startswith("/"):
        await state.clear()
        await message.answer("❌ ارسال لغو شد.", reply_markup=kb.back("adm:home"))
        return
    await state.update_data(chat_id=message.chat.id, msg_id=message.message_id)
    await state.set_state(None)
    total = len(await repo.all_user_ids())
    await message.answer(
        "📢 <b>پیش‌نمایش ارسال</b>\n\n"
        f"این پیام برای <b>{fa(total)}</b> کاربر ارسال می‌شه.\n"
        "تایید می‌کنی؟",
        reply_markup=kb.broadcast_confirm(),
    )


@router.callback_query(F.data == "bc:cancel")
async def cb_broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_panel(callback)
    await safe_answer(callback, "لغو شد")


@router.callback_query(F.data == "bc:go")
async def cb_broadcast_go(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    chat_id = data.get("chat_id")
    msg_id = data.get("msg_id")
    if not chat_id or not msg_id:
        await safe_answer(callback, "پیامی برای ارسال وجود ندارد.", alert=True)
        return
    await safe_answer(callback, "🚀 ارسال شروع شد")
    await send_screen(
        callback,
        "🚀 <b>ارسال همگانی شروع شد…</b>\nنتیجه بعد از اتمام برای شما ارسال می‌شود.",
        kb.back("adm:home"),
    )
    asyncio.create_task(
        _run_broadcast(bot, callback.from_user.id, int(chat_id), int(msg_id))
    )


async def _run_broadcast(bot: Bot, admin_id: int, chat_id: int, msg_id: int) -> None:
    users = await repo.all_user_ids()
    ok = fail = 0
    for user_id in users:
        try:
            await bot.copy_message(user_id, chat_id, msg_id)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    try:
        await bot.send_message(
            admin_id,
            "📢 <b>ارسال همگانی تمام شد</b>\n\n"
            f"✅ موفق: <b>{fa(ok)}</b>\n"
            f"❌ ناموفق: <b>{fa(fail)}</b>",
        )
    except Exception:
        log.warning("گزارش ارسال همگانی به ادمین نرسید")


# --------------------------------------------------------------------- dm


@router.callback_query(F.data == "adm:dm")
async def cb_dm(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.dm_uid)
    await send_screen(
        callback,
        "✉️ <b>پیام به کاربر</b>\n\nآیدی عددی کاربر رو بفرست:",
        kb.cancel(),
    )
    await safe_answer(callback)


async def _ask_dm_content(event: Message | CallbackQuery, state: FSMContext, user_id: int) -> None:
    await state.set_state(Admin.dm_content)
    await state.update_data(uid=user_id)
    await send_screen(
        event,
        f"✉️ پیامی که می‌خوای برای <code>{user_id}</code> ارسال بشه رو بفرست:",
        kb.cancel(),
    )


@router.message(Admin.dm_uid)
async def on_dm_uid(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("❌ آیدی عددی معتبر نیست.", reply_markup=kb.cancel())
        return
    user_id = int(raw)
    if await repo.get_user(user_id) is None:
        await message.answer("❌ کاربری با این آیدی پیدا نشد.", reply_markup=kb.cancel())
        return
    await _ask_dm_content(message, state, user_id)


@router.callback_query(F.data.regexp(r"^usr:msg:\d+$"))
async def cb_user_msg(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = int((callback.data or "").split(":")[2])
    await _ask_dm_content(callback, state, user_id)
    await safe_answer(callback)


@router.message(Admin.dm_content)
async def on_dm_content(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    user_id = int(data.get("uid") or 0)
    await state.clear()
    try:
        await bot.copy_message(user_id, message.chat.id, message.message_id)
        await message.answer(f"✅ پیام برای <code>{user_id}</code> ارسال شد.")
    except Exception as exc:
        log.warning("ارسال پیام ادمین به %s ناموفق: %s", user_id, exc)
        await message.answer(
            f"⚠️ ارسال ناموفق بود؛ احتمالاً کاربر ربات را بلاک کرده است.\n<code>{exc}</code>"
        )


# ---------------------------------------------------------------- userinfo


@router.callback_query(F.data == "adm:userinfo")
async def cb_userinfo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.user_uid)
    await send_screen(
        callback,
        "👤 <b>اطلاعات کاربر</b>\n\nآیدی عددی کاربر رو بفرست:",
        kb.cancel(),
    )
    await safe_answer(callback)


@router.message(Admin.user_uid)
async def on_user_uid(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("❌ آیدی عددی معتبر نیست.", reply_markup=kb.cancel())
        return
    user_id = int(raw)
    await state.clear()
    await _send_user_card(message, user_id)


async def _send_user_card(event: Message | CallbackQuery, user_id: int) -> bool:
    user = await repo.get_user(user_id)
    if user is None:
        if isinstance(event, CallbackQuery):
            await safe_answer(event, "کاربر یافت نشد", alert=True)
        else:
            await event.answer("❌ کاربر یافت نشد.", reply_markup=kb.back("adm:home"))
        return False
    summary = await repo.user_summary(user_id)
    username = f"@{esc(user['username'])}" if user["username"] else "—"
    text = (
        "👤 <b>اطلاعات کاربر</b>\n"
        "\n"
        f"🧑 نام: <b>{esc((user['first_name'] or '') + ' ' + (user['last_name'] or ''))}</b>\n"
        f"🆔 آیدی: <code>{user_id}</code>\n"
        f"🔗 یوزرنیم: {username}\n"
        f"💰 موجودی: <b>{money(user['balance'])}</b>\n"
        f"🧾 تعداد خرید: <b>{fa(summary['orders_count'])}</b>\n"
        f"💸 مجموع خرید: <b>{money(summary['total_spent'])}</b>\n"
        f"📅 عضویت: {jalali(user['created_at'], with_time=False)}\n"
        f"🎧 مکالمه پشتیبانی: {'باز' if user['support_open'] else 'بسته'}\n"
        f"🚫 مسدود: {'بله' if user['is_blocked'] else 'خیر'}"
    )
    await send_screen(
        event, text, kb.user_admin_card(user_id, bool(user["is_blocked"]))
    )
    return True


@router.callback_query(F.data.regexp(r"^usr:(block|unblock):\d+$"))
async def cb_user_block(callback: CallbackQuery, bot: Bot) -> None:
    _, action, raw_uid = (callback.data or "").split(":")
    user_id = int(raw_uid)
    blocked = action == "block"
    await repo.set_user_blocked(user_id, blocked)
    await safe_answer(callback, "انجام شد")
    await _send_user_card(callback, user_id)
    try:
        await bot.send_message(
            user_id,
            "⛔️ دسترسی شما به ربات مسدود شد."
            if blocked
            else "✅ دسترسی شما به ربات باز شد.",
        )
    except Exception:
        pass


# ------------------------------------------------------------ card settings


def _normalize_card(raw: str) -> str | None:
    digits = (
        (raw or "")
        .translate(_DIGITS)
        .replace(" ", "")
        .replace("-", "")
        .replace("_", "")
    )
    return digits if len(digits) == 16 and digits.isdigit() else None


@router.callback_query(F.data == "adm:card")
async def cb_card(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    card_number = await repo.get_setting("card_number")
    card_holder = await repo.get_setting("card_holder")
    text = (
        "💳 <b>تنظیمات کارت</b>\n"
        "\n"
        f"🏦 شماره کارت: <code>{esc(card_number) or '—'}</code>\n"
        f"👤 نام مالک: <b>{esc(card_holder) or '—'}</b>\n"
        "\n"
        "<i>کاربران برای شارژ کیف پول، مبلغ را به این کارت واریز می‌کنند.</i>"
    )
    await send_screen(callback, text, kb.card_settings_edit())
    await safe_answer(callback)


@router.callback_query(F.data == "card:edit")
async def cb_card_edit(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Admin.card_number)
    await send_screen(
        callback,
        "💳 شماره کارت ۱۶ رقمی رو بفرست:",
        kb.cancel("adm:card"),
    )
    await safe_answer(callback)


@router.message(Admin.card_number)
async def on_card_number(message: Message, state: FSMContext) -> None:
    card = _normalize_card(message.text or "")
    if not card:
        await message.answer(
            "❌ شماره کارت باید ۱۶ رقم باشد.", reply_markup=kb.cancel("adm:card")
        )
        return
    await state.update_data(card_number=card)
    await state.set_state(Admin.card_holder)
    await message.answer(
        f"✅ شماره کارت: <code>{card}</code>\n\n"
        "حالا نام و نام خانوادگی مالک کارت رو بفرست:",
        reply_markup=kb.cancel("adm:card"),
    )


@router.message(Admin.card_holder)
async def on_card_holder(message: Message, state: FSMContext) -> None:
    holder = (message.text or "").strip()
    if not (2 <= len(holder) <= 60):
        await message.answer(
            "❌ نام مالک باید بین ۲ تا ۶۰ کاراکتر باشد.",
            reply_markup=kb.cancel("adm:card"),
        )
        return
    data = await state.get_data()
    card = data.get("card_number") or ""
    await repo.set_setting("card_number", card)
    await repo.set_setting("card_holder", holder)
    await state.clear()
    await message.answer(
        "✅ <b>اطلاعات کارت ذخیره شد</b>\n\n"
        f"🏦 <code>{esc(card)}</code>\n"
        f"👤 <b>{esc(holder)}</b>"
    )


@router.callback_query(F.data == "adm:remote_admin")
async def cb_remote_admin(callback: CallbackQuery, state: FSMContext) -> None:
    current = await repo.get_setting("remote_admin", "@NexoSupport")
    await state.set_state(Admin.remote_admin)
    await send_screen(
        callback,
        "🔗 <b>آیدی ادمین خدمات ریموت</b>\n\n"
        f"مقدار فعلی: <b>{esc(current) or '—'}</b>\n\n"
        "یوزرنیم ادمین رو بفرست (با یا بدون @) تا بعد از پرداخت به کاربر نشان داده بشه.\n"
        "<i>مثال: @NexoSupport</i>",
        kb.cancel("adm:home"),
    )
    await safe_answer(callback)


@router.message(Admin.remote_admin)
async def on_remote_admin(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value or len(value) > 64:
        await message.answer(
            "❌ مقدار نامعتبر است. یوزرنیم یا آیدی عددی بفرست.",
            reply_markup=kb.cancel("adm:home"),
        )
        return
    await repo.set_setting("remote_admin", value)
    await state.clear()
    await message.answer(
        f"✅ آیدی ادمین ریموت روی <b>{esc(value)}</b> تنظیم شد."
    )


# ------------------------------------------------------------- review ops


@router.callback_query(F.data.startswith("tp:ok:"))
async def cb_topup_ok(callback: CallbackQuery, bot: Bot) -> None:
    try:
        payment_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    result = await repo.approve_topup(payment_id, callback.from_user.id)
    if result is None:
        await safe_answer(callback, "این رسید قبلاً بررسی شده است.", alert=True)
        return
    await safe_answer(callback, "✅ تایید شد و کیف پول شارژ شد")
    await _mark_admin_message(callback, "✅ تایید شد")
    try:
        await bot.send_message(
            result["user_id"],
            "✅ <b>رسید شما تایید شد</b>\n"
            "\n"
            f"💵 مبلغ شارژ: <b>{money(result['amount'])}</b>\n"
            f"💰 موجودی جدید: <b>{money(result['balance'])}</b>\n"
            "\n"
            "حالا می‌تونی خرید کنی 🛒",
        )
    except Exception as exc:
        log.warning("اطلاع تایید شارژ به %s نرسید: %s", result["user_id"], exc)


async def _mark_admin_message(callback: CallbackQuery, label: str) -> None:
    message = callback.message
    if message is None or not message.text:
        return
    try:
        await message.edit_text(f"{message.html_text}\n\n{label}", reply_markup=None)
    except Exception:
        pass


@router.callback_query(F.data.startswith("tp:no:"))
async def cb_topup_no(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        payment_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    payment = await repo.get_topup(payment_id)
    if payment is None or payment["status"] != "pending":
        await safe_answer(callback, "این رسید قبلاً بررسی شده است.", alert=True)
        return
    await state.set_state(Admin.topup_reason)
    await state.update_data(payment_id=payment_id)
    await send_screen(
        callback,
        f"❌ <b>رد رسید #{payment_id}</b>\n\n"
        f"💵 مبلغ: <b>{money(payment['amount'])}</b>\n"
        "دلیل رد رو بنویس (برای کاربر ارسال می‌شه):",
        kb.cancel("adm:home"),
    )
    await safe_answer(callback)


@router.message(Admin.topup_reason)
async def on_topup_reason(message: Message, state: FSMContext, bot: Bot) -> None:
    reason = (message.text or "").strip()
    if len(reason) < 2:
        await message.answer("❌ دلیل رو کامل‌تر بنویس.", reply_markup=kb.cancel("adm:home"))
        return
    data = await state.get_data()
    payment_id = int(data.get("payment_id") or 0)
    result = await repo.reject_topup(payment_id, message.from_user.id, reason)
    await state.clear()
    if result is None:
        await message.answer("⚠️ این رسید قبلاً بررسی شده است.", reply_markup=kb.back("adm:home"))
        return
    await message.answer(
        f"❌ رسید #{payment_id} رد شد و به کاربر اطلاع داده شد.",
        reply_markup=kb.back("adm:home"),
    )
    try:
        await bot.send_message(
            result["user_id"],
            "❌ <b>رسید شما تایید نشد</b>\n"
            "\n"
            f"💵 مبلغ: <b>{money(result['amount'])}</b>\n"
            f"📝 دلیل: {esc(reason)}\n"
            "\n"
            "در صورت اعتراض از بخش پشتیبانی پیام بده.",
        )
    except Exception as exc:
        log.warning("اطلاع رد رسید به %s نرسید: %s", result["user_id"], exc)


@router.callback_query(F.data.startswith("rr:ok:"))
async def cb_remote_ok(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        request_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    request = await repo.get_remote(request_id)
    if request is None or request["status"] != "pending":
        await safe_answer(callback, "این درخواست قبلاً بررسی شده است.", alert=True)
        return
    await state.set_state(Admin.remote_price)
    await state.update_data(request_id=request_id)
    await send_screen(
        callback,
        f"✅ <b>تایید درخواست #{request_id}</b>\n\n"
        f"👤 کاربر: <code>{request['user_id']}</code>\n"
        f"💬 {esc(short(request['description'], 200))}\n\n"
        "مبلغ هزینه رو به تومان بفرست (برای کاربر ارسال می‌شه):",
        kb.cancel("adm:home"),
    )
    await safe_answer(callback)


@router.message(Admin.remote_price)
async def on_remote_price(message: Message, state: FSMContext) -> None:
    price = parse_amount(message.text or "")
    if not price:
        await message.answer("❌ مبلغ نامعتبر است.", reply_markup=kb.cancel("adm:home"))
        return
    data = await state.get_data()
    request_id = int(data.get("request_id") or 0)
    request = await repo.approve_remote(request_id, price, message.from_user.id)
    await state.clear()
    if request is None:
        await message.answer("⚠️ این درخواست قبلاً بررسی شده است.", reply_markup=kb.back("adm:home"))
        return

    user = await repo.get_user(request["user_id"])
    balance = int(user["balance"]) if user else 0
    admin_value = await repo.get_setting("remote_admin", "@NexoSupport")
    admin_text, admin_url = user_link_for_admin(admin_value)
    text = (
        "✅ <b>درخواست ریموت شما تایید شد</b>\n"
        "\n"
        f"🔢 شماره درخواست: <code>#{request_id}</code>\n"
        f"💵 هزینه: <b>{money(price)}</b>\n"
        f"💰 موجودی شما: <b>{money(balance)}</b>\n"
        "\n"
        "برای ادامه‌ی کار، هزینه رو از کیف پول پرداخت کن یا موجودی رو افزایش بده.\n"
        f"👨‍💻 ادمین پیگیری: <b>{esc(admin_text)}</b>"
    )
    try:
        await message.bot.send_message(
            request["user_id"],
            text,
            reply_markup=kb.remote_user_actions(request_id, price, balance, admin_url),
        )
    except Exception as exc:
        log.warning("اطلاع تایید ریموت به %s نرسید: %s", request["user_id"], exc)

    await message.answer(
        f"✅ درخواست #{request_id} با مبلغ <b>{money(price)}</b> تایید شد.",
        reply_markup=kb.back("adm:home"),
    )
    await notify_admins(
        message.bot,
        f"✅ درخواست ریموت <code>#{request_id}</code> با مبلغ "
        f"<b>{money(price)}</b> تایید شد.\n"
        f"👤 ادمین: {user_tag(message.from_user.id, message.from_user.first_name or '')}",
    )


@router.callback_query(F.data.startswith("rr:no:"))
async def cb_remote_no(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        request_id = int((callback.data or "").split(":")[2])
    except (IndexError, ValueError):
        await safe_answer(callback)
        return
    request = await repo.get_remote(request_id)
    if request is None or request["status"] != "pending":
        await safe_answer(callback, "این درخواست قبلاً بررسی شده است.", alert=True)
        return
    await state.set_state(Admin.remote_reason)
    await state.update_data(request_id=request_id)
    await send_screen(
        callback,
        f"❌ <b>رد درخواست #{request_id}</b>\n\n"
        "دلیل رد رو بنویس (برای کاربر ارسال می‌شه):",
        kb.cancel("adm:home"),
    )
    await safe_answer(callback)


@router.message(Admin.remote_reason)
async def on_remote_reason(message: Message, state: FSMContext, bot: Bot) -> None:
    reason = (message.text or "").strip()
    if len(reason) < 2:
        await message.answer("❌ دلیل رو کامل‌تر بنویس.", reply_markup=kb.cancel("adm:home"))
        return
    data = await state.get_data()
    request_id = int(data.get("request_id") or 0)
    request = await repo.reject_remote(request_id, reason, message.from_user.id)
    await state.clear()
    if request is None:
        await message.answer("⚠️ این درخواست قبلاً بررسی شده است.", reply_markup=kb.back("adm:home"))
        return
    try:
        await bot.send_message(
            request["user_id"],
            "❌ <b>درخواست ریموت شما رد شد</b>\n"
            "\n"
            f"🔢 درخواست: <code>#{request_id}</code>\n"
            f"📝 دلیل: {esc(reason)}\n"
            "\n"
            "در صورت سوال از بخش پشتیبانی پیام بده.",
        )
    except Exception as exc:
        log.warning("اطلاع رد ریموت به %s نرسید: %s", request["user_id"], exc)
    await message.answer(
        f"❌ درخواست #{request_id} رد شد.",
        reply_markup=kb.back("adm:home"),
    )


# ------------------------------------------------------------------ backup


@router.callback_query(F.data == "adm:backup")
async def cb_backup(callback: CallbackQuery, bot: Bot) -> None:
    await safe_answer(callback, "⏳ در حال ساخت بکاپ…")
    sent = await send_backup(bot, "manual")
    if sent:
        await callback.message.answer("✅ بکاپ ساخته و برای ادمین‌ها ارسال شد.")
    else:
        await callback.message.answer("⚠️ ارسال بکاپ ناموفق بود.")
