"""مسیریابی دکمه‌های اصلی منو به هندلرهای هر بخش."""

from __future__ import annotations

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.handlers import buy, profile, remote, support, topup


async def route(
    action: str, event: Message | CallbackQuery, state: FSMContext
) -> None:
    if action == "buy":
        await buy.open_buy(event, state)
    elif action == "profile":
        await profile.open_profile(event, state, event.from_user.id)
    elif action == "topup":
        await topup.open_topup(event, state)
    elif action == "remote":
        await remote.open_remote(event, state)
    elif action == "support":
        await support.open_support(event, state)
