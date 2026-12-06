"""فیلترهای سفارشی."""

from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app import repo
from app.config import settings


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return settings.is_admin(user.id if user else None)


class SupportActive(BaseFilter):
    """پیام‌های کاربری که مکالمه‌ی پشتیبانی باز دارد (و در میانه‌ی هیچ فرمی نیست)."""

    async def __call__(self, message: Message, state: FSMContext) -> bool:
        if message.from_user is None:
            return False
        if message.chat.type != "private":
            return False
        if await state.get_state() is not None:
            return False
        return await repo.is_support_open(message.from_user.id)
