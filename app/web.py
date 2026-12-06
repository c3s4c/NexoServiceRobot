"""وب‌سرور کوچک برای اندپوینت /health و بیدار نگه داشتن سرویس روی Render."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from aiohttp import web

STARTED_AT = time.time()


async def health(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "status": "ok",
            "service": "NexoServiceBot",
            "brand": "Nexorium",
            "uptime_seconds": int(time.time() - STARTED_AT),
            "time": datetime.now(UTC).isoformat(),
        },
        headers={"Cache-Control": "no-store"},
    )


async def root(request: web.Request) -> web.Response:
    return web.Response(
        text=(
            "<h3>NexoService Bot</h3>"
            "<p>Status: OK ✅</p>"
            "<p>Health: <a href='/health'>/health</a></p>"
        ),
        content_type="text/html",
    )


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", root)
    app.router.add_get("/health", health)
    app.router.add_get("/healthz", health)
    return app
