"""ثبت روترها به ترتیب اولویت."""

from __future__ import annotations

from aiogram import Dispatcher


def setup_routers(dp: Dispatcher) -> None:
    from app.handlers import admin, buy, profile, remote, start, support, topup

    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(topup.router)
    dp.include_router(buy.router)
    dp.include_router(profile.router)
    dp.include_router(remote.router)
    dp.include_router(support.router)
