"""هندلرهای منوی اصلی و شروع."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app import keyboards as kb
from app import texts
from app.config import settings
from app.handlers import menu
from app.utils import safe_answer, send_screen

router = Router(name="start")
router.message.filter(F.chat.type == "private")


def _menu_kb(user_id: int) -> InlineKeyboardMarkup:
    return kb.main_menu_inline(settings.is_admin(user_id))


async def show_home(event: Message | CallbackQuery) -> None:
    name = getattr(event.from_user, "first_name", None) or "دوست عزیز"
    await send_screen(event, texts.welcome(name), _menu_kb(event.from_user.id))


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    name = message.from_user.first_name or "دوست عزیز"
    await message.answer(
        "⌨️ منوی همیشگی فعال شد — از دکمه‌های پایین یا منوی زیر استفاده کن.",
        reply_markup=kb.main_menu_reply(),
    )
    await message.answer(
        texts.welcome(name),
        reply_markup=_menu_kb(message.from_user.id),
    )


@router.message(Command("help"))
async def cmd_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        texts.HELP,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[kb.back_home()]]),
    )


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    await message.answer(
        f"🆔 آیدی عددی شما:\n<code>{message.from_user.id}</code>\n"
        f"👤 نام: {message.from_user.full_name}"
    )


@router.callback_query(F.data.startswith("menu:"))
async def cb_menu(callback: CallbackQuery, state: FSMContext) -> None:
    action = (callback.data or "").split(":", 1)[-1]
    if action == "home":
        await state.clear()
        await show_home(callback)
    elif action == "help":
        await state.clear()
        await send_screen(
            callback,
            texts.HELP,
            InlineKeyboardMarkup(inline_keyboard=[[kb.back_home()]]),
        )
    else:
        await menu.route(action, callback, state)
    await safe_answer(callback)


@router.message(F.text.in_(kb.MENU_TEXTS))
async def menu_text(message: Message, state: FSMContext) -> None:
    action = kb.MENU_TEXTS[message.text]
    if action == "help":
        await state.clear()
        await message.answer(
            texts.HELP,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[kb.back_home()]]),
        )
        return
    await menu.route(action, message, state)


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await safe_answer(callback)


@router.callback_query(F.data == "cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_home(callback)
    await safe_answer(callback, "لغو شد")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await show_home(message)
