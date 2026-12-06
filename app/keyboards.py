"""کیبوردها و دکمه‌های ربات."""

from __future__ import annotations

from aiogram.types import (
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.utils import fa

BTN_BUY = "🛒 خرید سرویس"
BTN_REMOTE = "🖥 خدمات ریموت"
BTN_PROFILE = "👤 پروفایل من"
BTN_TOPUP = "💳 افزایش موجودی"
BTN_SUPPORT = "🎧 پشتیبانی"
BTN_HELP = "❓ راهنما"

MENU_TEXTS = {
    BTN_BUY: "buy",
    BTN_REMOTE: "remote",
    BTN_PROFILE: "profile",
    BTN_TOPUP: "topup",
    BTN_SUPPORT: "support",
    BTN_HELP: "help",
}

PRIMARY = "primary"
SUCCESS = "success"
DANGER = "danger"


def B(
    text: str,
    cb: str | None = None,
    *,
    style: str | None = None,
    url: str | None = None,
    copy: str | None = None,
) -> InlineKeyboardButton:
    kwargs = {"text": text}
    if style:
        kwargs["style"] = style
    if cb is not None:
        kwargs["callback_data"] = cb
    elif url is not None:
        kwargs["url"] = url
    elif copy is not None:
        kwargs["copy_text"] = CopyTextButton(text=copy)
    return InlineKeyboardButton(**kwargs)


def main_menu_inline(is_admin: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [B(BTN_BUY, "menu:buy", style=SUCCESS)],
        [B(BTN_REMOTE, "menu:remote", style=PRIMARY)],
        [
            B(BTN_PROFILE, "menu:profile", style=PRIMARY),
            B(BTN_TOPUP, "menu:topup", style=PRIMARY),
        ],
        [
            B(BTN_SUPPORT, "menu:support", style=PRIMARY),
            B(BTN_HELP, "menu:help", style=PRIMARY),
        ],
    ]
    if is_admin:
        rows.append([B("⚙️ پنل مدیریت", "adm:home", style=DANGER)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu_reply() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_BUY, style=SUCCESS)],
            [KeyboardButton(text=BTN_REMOTE, style=PRIMARY)],
            [
                KeyboardButton(text=BTN_PROFILE, style=PRIMARY),
                KeyboardButton(text=BTN_TOPUP, style=PRIMARY),
            ],
            [
                KeyboardButton(text=BTN_SUPPORT, style=PRIMARY),
                KeyboardButton(text=BTN_HELP, style=PRIMARY),
            ],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="یک گزینه را انتخاب کنید…",
    )


def back_home(style: str | None = None) -> InlineKeyboardButton:
    return B("🏠 منوی اصلی", "menu:home", style=style or PRIMARY)


def cancel(cb: str = "cancel") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[B("❌ انصراف", cb, style=DANGER)]])


def back(cb: str = "menu:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[B("🔙 بازگشت", cb)]])


def buy_list(services: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for svc in services:
        stock = svc["stock"]
        label = f"{svc['emoji']} خرید {svc['name']} — {svc['price_fa']}"
        if stock == 0:
            label += " (ناموجود)"
        rows.append([B(label, f"buy:svc:{svc['id']}", style=PRIMARY)])
    rows.append([back_home()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def buy_confirm(service_id: int, enough_balance: bool, has_stock: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_stock and enough_balance:
        rows.append([B("✅ تایید و خرید", f"buy:do:{service_id}", style=SUCCESS)])
    elif has_stock:
        rows.append([B("➕ افزایش موجودی", "menu:topup", style=SUCCESS)])
    rows.append([B("🔙 بازگشت به فروشگاه", "menu:buy")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def topup_options() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("💳 کارت به کارت", "topup:card", style=SUCCESS)],
            [B("🌐 درگاه پرداخت (به‌زودی)", "topup:gateway", style=PRIMARY)],
            [back_home()],
        ]
    )


def payment_card(
    card_number: str, card_holder: str, amount: int
) -> InlineKeyboardMarkup:
    rial = amount * 10
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("📋 کپی شماره کارت", copy=card_number, style=PRIMARY)],
            [B("📋 کپی مبلغ به ریال", copy=f"{rial:,}", style=PRIMARY)],
            [B("📋 کپی مبلغ به تومان", copy=f"{amount:,}", style=PRIMARY)],
            [B("✅ پرداخت کردم", "topup:paid", style=SUCCESS)],
            [B("❌ انصراف", "topup:cancel", style=DANGER)],
        ]
    )


def profile_tabs(tab: str, page: int, pages: int) -> InlineKeyboardMarkup:
    rows = []
    orders_style = SUCCESS if tab == "o" else PRIMARY
    tx_style = SUCCESS if tab == "t" else PRIMARY
    rows.append(
        [
            B("🧾 خریدهای من", "prof:o:1", style=orders_style),
            B("💳 تراکنش‌ها", "prof:t:1", style=tx_style),
        ]
    )
    if pages > 1:
        rows.append(
            [
                B("◀️", f"prof:{tab}:{max(1, page - 1)}"),
                B(f"صفحه {fa(page)} از {fa(pages)}", "noop", style=PRIMARY),
                B("▶️", f"prof:{tab}:{min(pages, page + 1)}"),
            ]
        )
    rows.append([back_home()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def support_end() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[B("🔚 اتمام مکالمه", "sup:end", style=DANGER)]]
    )


def support_admin_close(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("🔚 بستن مکالمه از طرف پشتیبانی", f"sup:close:{user_id}", style=DANGER)]
        ]
    )


def remote_intro() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("📝 ثبت درخواست", "remote:new", style=SUCCESS)],
            [back_home()],
        ]
    )


def remote_user_actions(
    request_id: int, price: int, balance: int, admin_url: str | None = None
) -> InlineKeyboardMarkup:
    rows = []
    if balance >= price:
        rows.append([B("✅ پرداخت از کیف پول", f"rr:pay:{request_id}", style=SUCCESS)])
    else:
        rows.append([B("➕ افزایش موجودی", "menu:topup", style=SUCCESS)])
    if admin_url:
        rows.append([B("💬 پیام به ادمین", url=admin_url, style=PRIMARY)])
    rows.append([B("❌ انصراف از درخواست", f"rr:cancel:{request_id}", style=DANGER)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_contact(admin_text: str, url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B(f"💬 پیام به {admin_text}", url=url, style=PRIMARY)],
            [back_home()],
        ]
    )


def remote_review(request_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                B("✅ تایید", f"rr:ok:{request_id}", style=SUCCESS),
                B("❌ رد", f"rr:no:{request_id}", style=DANGER),
            ]
        ]
    )


def topup_review(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                B("✅ تایید و شارژ", f"tp:ok:{payment_id}", style=SUCCESS),
                B("❌ رد رسید", f"tp:no:{payment_id}", style=DANGER),
            ]
        ]
    )


# ------------------------------------------------------------------ admin


def admin_panel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("🧰 مدیریت سرویس‌ها", "adm:services", style=PRIMARY)],
            [B("📊 آمار و فروش", "adm:stats", style=PRIMARY)],
            [
                B("💰 موجودی کاربر", "adm:balance", style=PRIMARY),
                B("📢 پیام همگانی", "adm:broadcast", style=PRIMARY),
            ],
            [
                B("✉️ پیام به کاربر", "adm:dm", style=PRIMARY),
                B("👤 اطلاعات کاربر", "adm:userinfo", style=PRIMARY),
            ],
            [
                B("💳 تنظیمات کارت", "adm:card", style=PRIMARY),
                B("🔗 آیدی ادمین ریموت", "adm:remote_admin", style=PRIMARY),
            ],
            [B("🗄 بکاپ فوری", "adm:backup", style=PRIMARY)],
            [B("✖️ بستن پنل", "adm:close", style=DANGER)],
        ]
    )


def admin_services(services: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for svc in services:
        state = "" if svc["is_active"] else " ⛔"
        rows.append(
            [
                B(
                    f"{svc['emoji']} {svc['name']}{state} | {svc['stock']} عدد",
                    f"svc:{svc['id']}",
                    style=PRIMARY,
                )
            ]
        )
    rows.append([B("➕ افزودن سرویس جدید", "svc:add", style=SUCCESS)])
    rows.append([B("🔙 بازگشت به پنل", "adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def service_detail(service_id: int, is_active: bool) -> InlineKeyboardMarkup:
    toggle = B(
        "⛔ غیرفعال کردن" if is_active else "🟢 فعال کردن",
        f"svc:toggle:{service_id}",
        style=PRIMARY,
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("➕ افزودن موجودی", f"svc:stock:{service_id}", style=SUCCESS)],
            [
                B("💵 تغییر قیمت", f"svc:price:{service_id}", style=PRIMARY),
                B("✏️ تغییر نام", f"svc:name:{service_id}", style=PRIMARY),
            ],
            [B("📦 مدیریت موجودی", f"svc:items:{service_id}:1", style=PRIMARY)],
            [
                toggle,
                B("🗑 حذف سرویس", f"svc:del:{service_id}", style=DANGER),
            ],
            [B("🔙 بازگشت", "adm:services")],
        ]
    )


def service_delete_confirm(service_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("🗑 حذف قطعی", f"svc:delok:{service_id}", style=DANGER)],
            [B("🔙 بازگشت", f"svc:{service_id}")],
        ]
    )


def stock_items(service_id: int, items: list[dict], page: int, pages: int) -> InlineKeyboardMarkup:
    rows = []
    for item in items:
        rows.append(
            [
                B(
                    f"🗑 حذف #{item['id']} | {item['preview']}",
                    f"stk:del:{item['id']}:{service_id}:{page}",
                    style=DANGER,
                )
            ]
        )
    if pages > 1:
        rows.append(
            [
                B("◀️", f"svc:items:{service_id}:{max(1, page - 1)}"),
                B(f"صفحه {fa(page)} از {fa(pages)}", "noop", style=PRIMARY),
                B("▶️", f"svc:items:{service_id}:{min(pages, page + 1)}"),
            ]
        )
    rows.append([B("🔙 بازگشت", f"svc:{service_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_admin_card(user_id: int, is_blocked: bool) -> InlineKeyboardMarkup:
    block_label = "🔓 رفع مسدودی" if is_blocked else "🚫 مسدود کردن"
    block_cb = f"usr:unblock:{user_id}" if is_blocked else f"usr:block:{user_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                B("➕ افزایش موجودی", f"bal:add:{user_id}", style=SUCCESS),
                B("➖ کاهش موجودی", f"bal:sub:{user_id}", style=DANGER),
            ],
            [B("✉️ ارسال پیام", f"usr:msg:{user_id}", style=PRIMARY)],
            [B(block_label, block_cb, style=PRIMARY)],
            [B("🔙 بازگشت", "adm:home")],
        ]
    )


def balance_result(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                B("➕ افزایش مجدد", f"bal:add:{user_id}", style=SUCCESS),
                B("➖ کاهش مجدد", f"bal:sub:{user_id}", style=DANGER),
            ],
            [B("🔙 پنل مدیریت", "adm:home")],
        ]
    )


def card_settings_edit() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("✏️ تغییر شماره کارت و نام مالک", "card:edit", style=PRIMARY)],
            [B("🔙 بازگشت به پنل", "adm:home")],
        ]
    )


def broadcast_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [B("✅ ارسال برای همه", "bc:go", style=SUCCESS)],
            [B("❌ انصراف", "bc:cancel", style=DANGER)],
        ]
    )
