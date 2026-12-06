"""تنظیمات مرکزی ربات (از متغیرهای محیطی خوانده می‌شود)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_ids(raw: str) -> tuple[int, ...]:
    ids: list[int] = []
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            ids.append(int(part))
    return tuple(ids)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    admin_ids: tuple[int, ...]

    port: int = 8080
    timezone: str = "Asia/Tehran"

    # محدوده‌ی مجاز شارژ کارت به کارت (تومان)
    min_topup: int = 50_000
    max_topup: int = 10_000_000

    # ضد اسپم پشتیبانی
    support_min_gap: float = 1.5  # حداقل فاصله بین دو پیام (ثانیه)
    support_window_limit: int = 25  # حداکثر پیام در هر پنجره
    support_window: int = 60  # طول پنجره (ثانیه)

    backup_interval_hours: int = 24
    backup_check_seconds: int = 3600

    brand: str = "NexoService"
    parent_brand: str = "Nexorium"

    def is_admin(self, user_id: int | None) -> bool:
        return bool(user_id) and int(user_id) in self.admin_ids


settings = Settings(
    bot_token=os.getenv("BOT_TOKEN", "").strip(),
    database_url=os.getenv("DATABASE_URL", "").strip(),
    admin_ids=_parse_ids(
        os.getenv("ADMIN_IDS", "5163474824,7443975917")
    ),
    port=int(os.getenv("PORT", "8080")),
    backup_interval_hours=int(os.getenv("BACKUP_INTERVAL_HOURS", "24")),
    support_min_gap=float(os.getenv("SUPPORT_MIN_GAP", "1.5")),
    support_window_limit=int(os.getenv("SUPPORT_WINDOW_LIMIT", "25")),
    support_window=int(os.getenv("SUPPORT_WINDOW", "60")),
)
