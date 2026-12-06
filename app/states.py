"""وضعیت‌های مکالمه‌ای (FSM)."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class Topup(StatesGroup):
    amount = State()
    receipt = State()


class Remote(StatesGroup):
    description = State()


class Admin(StatesGroup):
    service_name = State()
    service_price = State()
    service_rename = State()
    service_price_edit = State()
    stock_add = State()

    balance_uid = State()
    balance_amount = State()

    broadcast = State()

    dm_uid = State()
    dm_content = State()

    user_uid = State()

    card_number = State()
    card_holder = State()

    remote_admin = State()

    topup_reason = State()
    remote_price = State()
    remote_reason = State()
