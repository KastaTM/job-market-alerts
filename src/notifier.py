"""Telegram notifications (Bot API ``sendMessage``)."""

from __future__ import annotations

import html
import logging
import os
import time
from collections.abc import Callable
from datetime import date

import requests

from src.models import JobPosting

log = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LOCATIONS_SHOWN = 3


class NotificationError(RuntimeError):
    """Raised when a message could not be delivered. Never contains the bot token."""


def format_date(iso: str | None) -> str:
    if not iso:
        return "no disponible"
    try:
        return date.fromisoformat(iso[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return iso


def format_locations(posting: JobPosting) -> str:
    locations = list(posting.locations)
    if not locations:
        return posting.country or "no disponible"
    shown = ", ".join(locations[:MAX_LOCATIONS_SHOWN])
    if len(locations) > MAX_LOCATIONS_SHOWN:
        shown += f" (+{len(locations) - MAX_LOCATIONS_SHOWN})"
    if len(locations) == 1 and posting.country and posting.country.lower() not in shown.lower():
        shown += f", {posting.country}"
    return shown


def format_message(posting: JobPosting) -> str:
    e = html.escape
    return (
        "🚀 <b>Nueva oferta de empleo</b>\n\n"
        f"🏢 Empresa: {e(posting.company)}\n\n"
        f"💼 Puesto: {e(posting.title)}\n\n"
        f"📍 Ubicación: {e(format_locations(posting))}\n\n"
        f"📅 Publicación: {e(format_date(posting.posted_date))}\n\n"
        f'🔗 <a href="{e(posting.url, quote=True)}">Ver oferta</a>'
    )


class TelegramNotifier:
    def __init__(
        self,
        token: str,
        chat_id: str,
        timeout: float = 15.0,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not token or not chat_id:
            raise ValueError("Telegram token and chat id are required")
        self._token = token
        self.chat_id = chat_id
        self.timeout = timeout
        self.session = session or requests.Session()
        self._sleep = sleep

    @classmethod
    def from_env(cls) -> "TelegramNotifier":
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat_id:
            raise NotificationError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
        return cls(token, chat_id)

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def send(self, posting: JobPosting) -> None:
        payload = {
            "chat_id": self.chat_id,
            "text": format_message(posting),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        url = API_URL.format(token=self._token)
        for attempt in (1, 2):
            try:
                response = self.session.post(url, json=payload, timeout=self.timeout)
            except requests.RequestException as exc:
                # The exception text includes the URL, i.e. the token: redact it.
                raise NotificationError(self._redact(f"{type(exc).__name__}: {exc}")) from None
            try:
                body = response.json()
            except ValueError:
                body = {}
            if response.status_code == 200 and body.get("ok"):
                return
            retry_after = (body.get("parameters") or {}).get("retry_after")
            if response.status_code == 429 and retry_after and attempt == 1:
                log.warning("Telegram rate limit, waiting %ss", retry_after)
                self._sleep(float(retry_after))
                continue
            description = body.get("description") or response.reason or ""
            raise NotificationError(self._redact(f"HTTP {response.status_code}: {description}"))
