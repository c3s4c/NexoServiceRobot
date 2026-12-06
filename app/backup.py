"""بکاپ خودکار ۲۴ ساعته از دیتابیس و ارسال آن برای ادمین‌ها."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import zipfile
from datetime import datetime

from aiogram import Bot
from aiogram.types import BufferedInputFile

from app import repo
from app.config import settings
from app.utils import now_tehran

log = logging.getLogger(__name__)

BACKUP_SETTING_KEY = "last_backup_at"


def build_zip(snapshot: dict[str, list[dict]]) -> bytes:
    stamp = now_tehran().strftime("%Y%m%d-%H%M")
    payload = json.dumps(
        {"generated_at": now_tehran().isoformat(), "tables": snapshot},
        ensure_ascii=False,
        indent=1,
    ).encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"nexoservice-{stamp}.json", payload)
    return buffer.getvalue()


async def send_backup(bot: Bot, reason: str = "auto") -> int:
    snapshot = await repo.backup_snapshot()
    data = build_zip(snapshot)
    filename = repo.make_backup_filename()
    total = sum(len(rows) for rows in snapshot.values())
    caption = (
        "🗄 <b>بکاپ دیتابیس NexoService</b>\n"
        f"📅 {now_tehran().strftime('%Y-%m-%d %H:%M')}\n"
        f"🗃 {total} رکورد در {len(snapshot)} جدول\n"
        f"📦 حجم: {len(data) / 1024:.1f} کیلوبایت\n"
        f"🔖 نوع: {'دستی' if reason == 'manual' else 'خودکار'}"
    )
    sent = 0
    for admin_id in settings.admin_ids:
        try:
            await bot.send_document(
                admin_id,
                BufferedInputFile(data, filename=filename),
                caption=caption,
            )
            sent += 1
        except Exception as exc:
            log.warning("ارسال بکاپ به ادمین %s ناموفق: %s", admin_id, exc)
    await repo.set_setting(BACKUP_SETTING_KEY, now_tehran().isoformat())
    return sent


async def backup_loop(bot: Bot) -> None:
    """هر ساعت چک می‌کند و اگر ۲۴ ساعت گذشته باشد بکاپ می‌فرستد."""
    await asyncio.sleep(90)
    while True:
        try:
            last_raw = await repo.get_setting(BACKUP_SETTING_KEY, "")
            due = True
            if last_raw:
                try:
                    last = datetime.fromisoformat(last_raw)
                    if last.tzinfo is None:
                        elapsed = now_tehran() - last.replace(tzinfo=now_tehran().tzinfo)
                    else:
                        elapsed = now_tehran() - last
                    due = elapsed.total_seconds() >= settings.backup_interval_hours * 3600
                except ValueError:
                    due = True
            if due:
                count = await send_backup(bot, "auto")
                log.info("بکاپ خودکار برای %s ادمین ارسال شد", count)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("خطا در بکاپ خودکار")
        await asyncio.sleep(settings.backup_check_seconds)
