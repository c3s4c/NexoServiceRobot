"""پروفایل کاربر: اطلاعات، خریدها و تراکنش‌ها با صفحه‌بندی."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app import keyboards as kb
from app import repo, texts
from app.utils import esc, fa, jalali, money, safe_answer, send_screen

router = Router(name="profile")
router.message.filter(F.chat.type == "private")

PER_PAGE = 4

_TX_KINDS = {
    "topup": "شارژ کیف پول",
    "purchase": "خرید سرویس",
    "remote": "خدمات ریموت",
    "admin": "تنظیم توسط ادمین",
    "refund": "بازگشت وجه",
}


async def _build(tab: str, page: int, user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    user = await repo.get_user(user_id)
    summary = await repo.user_summary(user_id)
    joined = jalali(user["created_at"], with_time=False) if user else "—"
    name = (user and (user["first_name"] or "کاربر")) or "کاربر"
    header = texts.profile_header(
        name=name,
        user_id=user_id,
        username=user["username"] if user else None,
        balance=int(user["balance"]) if user else 0,
        joined=joined,
        orders_count=summary["orders_count"],
        total_spent=summary["total_spent"],
    )

    if tab == "t":
        rows, total = await repo.tx_page(user_id, max(0, (page - 1) * PER_PAGE), PER_PAGE)
    else:
        rows, total = await repo.orders_page(
            user_id, max(0, (page - 1) * PER_PAGE), PER_PAGE
        )

    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    if page > pages:
        page = pages
        if tab == "t":
            rows, total = await repo.tx_page(
                user_id, (page - 1) * PER_PAGE, PER_PAGE
            )
        else:
            rows, total = await repo.orders_page(
                user_id, (page - 1) * PER_PAGE, PER_PAGE
            )

    if tab == "t":
        block = "💳 <b>سابقه‌ی تراکنش‌ها</b>\n"
        if not rows:
            block += "\nهنوز تراکنشی ثبت نشده 🙃\n"
        for row in rows:
            amount = int(row["amount"])
            sign = "➕" if amount >= 0 else "➖"
            status = {"done": "✅", "pending": "⏳", "rejected": "❌"}.get(
                row["status"], ""
            )
            kind = _TX_KINDS.get(row["kind"], row["kind"])
            block += (
                f"\n{sign} <b>{money(abs(amount))}</b> {status}\n"
                f"   {esc(kind)}\n"
                f"   🗓 {jalali(row['created_at'])}\n"
            )
    else:
        block = "🧾 <b>سرویس‌های خریداری‌شده</b>\n"
        if not rows:
            block += "\nهنوز خریدی ثبت نشده 🙃\n"
        for row in rows:
            block += (
                f"\n🧾 سفارش <code>#{row['id']}</code> — "
                f"<b>{esc(row['service_name'])}</b>\n"
                f"   💵 {money(row['price'])}\n"
                f"   🗓 {jalali(row['created_at'])}\n"
            )

    footer = f"\n📄 صفحه <b>{fa(page)}</b> از <b>{fa(pages)}</b>"
    return header + "\n" + block + footer, kb.profile_tabs(tab, page, pages)


async def open_profile(event: Message | CallbackQuery, state: FSMContext, user_id: int) -> None:
    await state.clear()
    text, markup = await _build("o", 1, user_id)
    await send_screen(event, text, markup)


@router.callback_query(F.data.startswith("prof:"))
async def cb_profile(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await safe_answer(callback)
        return
    tab = parts[1] if parts[1] in {"o", "t"} else "o"
    try:
        page = int(parts[2])
    except ValueError:
        page = 1
    text, markup = await _build(tab, max(1, page), callback.from_user.id)
    await send_screen(callback, text, markup)
    await safe_answer(callback)
