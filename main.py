"""نقطه‌ی ورود ربات NexoService — اجرا با Polling + وب‌سرور /health."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, ErrorEvent
from aiohttp import web

from app import db
from app.backup import backup_loop
from app.config import settings
from app.handlers import setup_routers
from app.middlewares import UserContextMiddleware
from app.web import create_app

try:  # اطمینان از پشتیبانی UTF-8 در ترمینال‌های ویندوز
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    stream=sys.stdout,
)
logging.getLogger("aiogram.event").setLevel(logging.WARNING)
log = logging.getLogger("nexoservice")


async def setup_commands(bot: Bot) -> None:
    common = [
        BotCommand(command="start", description="🏠 منوی اصلی"),
        BotCommand(command="help", description="❓ راهنما"),
        BotCommand(command="id", description="🆔 نمایش آیدی عددی من"),
    ]
    try:
        await bot.set_my_commands(common)
        admin_commands = common + [
            BotCommand(command="settings", description="⚙️ پنل مدیریت"),
        ]
        for admin_id in settings.admin_ids:
            try:
                await bot.set_my_commands(
                    admin_commands, scope=BotCommandScopeChat(chat_id=admin_id)
                )
            except Exception as exc:
                log.debug("تنظیم دستورات ادمین %s ناموفق: %s", admin_id, exc)
    except Exception as exc:
        log.warning("تنظیم دستورات ربات ناموفق: %s", exc)


async def main() -> None:
    if not settings.bot_token:
        raise SystemExit("❌ BOT_TOKEN تنظیم نشده است (متغیر محیطی یا فایل .env)")
    if not settings.database_url:
        raise SystemExit("❌ DATABASE_URL تنظیم نشده است (متغیر محیطی یا فایل .env)")
    if not settings.admin_ids:
        raise SystemExit("❌ ADMIN_IDS تنظیم نشده است")

    await db.connect()

    bot = Bot(
        settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(UserContextMiddleware())
    setup_routers(dp)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        log.exception("خطای مدیریت‌نشده: %s", event.exception, exc_info=event.exception)
        return True

    runner = web.AppRunner(create_app())
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=settings.port)
    await site.start()
    log.info("🌐 وب‌سرور روی پورت %s آماده است (/health)", settings.port)

    await setup_commands(bot)
    backup_task = asyncio.create_task(backup_loop(bot))

    me = await bot.get_me()
    log.info("🤖 ربات @%s آماده است — ادمین‌ها: %s", me.username, settings.admin_ids)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        backup_task.cancel()
        await runner.cleanup()
        await bot.session.close()
        await db.close()
        log.info("ربات متوقف شد")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit) as exc:
        if isinstance(exc, SystemExit) and exc.code:
            print(exc)
