"""Post the weekly digest to Telegram (a private chat, a group or a public channel).

Needs two environment variables (set as GitHub secrets):
  TELEGRAM_BOT_TOKEN  from @BotFather
  TELEGRAM_CHAT_ID    your user id, a group id, or "@yourchannel" for a public channel
If either is missing, this step is skipped.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from html import escape

from .models import Item

log = logging.getLogger(__name__)

LIMIT = 4000  # Telegram's hard limit is 4096 characters per message
ICON = {"high": "🔴", "medium": "🟡", "low": "⚪"}
HEADING = {"high": "High impact", "medium": "Watch", "low": "FYI"}


def site_url() -> str | None:
    if os.environ.get("RADAR_SITE_URL"):
        return os.environ["RADAR_SITE_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY")  # set automatically in GitHub Actions
    if repo and "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return None


def build_messages(week: str, note: str, items: list[Item], url: str | None,
                   include_fyi: bool = False) -> list[str]:
    """Telegram-flavoured HTML, split into messages that fit the size limit."""
    head = f"<b>🌍 Climate Reg Radar · {escape(week)}</b>\n\n<i>{escape(note)}</i>\n"
    blocks: list[str] = []
    for impact in ("high", "medium", "low"):
        group = [i for i in items if i.impact == impact]
        if not group or (impact == "low" and not include_fyi):
            continue
        blocks.append(f"\n<b>{ICON[impact]} {HEADING[impact]}</b>")
        for it in group:
            line = f'• <a href="{escape(it.link, quote=True)}">{escape(it.title)}</a> — {escape(it.publisher)}'
            if it.why_it_matters:
                line += f"\n   <i>{escape(it.why_it_matters)}</i>"
            elif it.summary:
                line += f"\n   {escape(it.summary)}"
            blocks.append(line)
    n_fyi = sum(i.impact == "low" for i in items)
    tail = ""
    if n_fyi and not include_fyi:
        tail += f"\n\n+ {n_fyi} FYI item{'s' if n_fyi != 1 else ''} on the full page."
    if url:
        tail += f'\n\n<a href="{escape(url, quote=True)}">Read the full digest →</a>'

    messages, current = [], head
    for b in blocks:
        if len(current) + len(b) + 1 > LIMIT:
            messages.append(current)
            current = ""
        current += b + "\n"
    if len(current) + len(tail) > LIMIT:
        messages.append(current)
        current = ""
    messages.append(current + tail)
    return [m.strip() for m in messages if m.strip()]


def _send(token: str, chat_id: str, text: str) -> None:
    body = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
        if not data.get("ok"):
            raise RuntimeError(data.get("description", "Telegram error"))


def send_telegram(week: str, note: str, items: list[Item]) -> bool:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        log.info("Telegram not configured; skipping")
        return False
    if not items:
        log.info("No new items; nothing sent to Telegram")
        return False
    include_fyi = os.environ.get("TELEGRAM_INCLUDE_FYI", "").lower() in ("1", "true", "yes")
    try:
        for msg in build_messages(week, note, items, site_url(), include_fyi):
            _send(token, chat, msg)
        log.info("Sent digest to Telegram")
        return True
    except Exception as exc:  # never fail the whole run because of a notification
        # don't log exc.url or the request: they contain the bot token
        log.warning("Telegram send failed: %s", getattr(exc, "reason", exc.__class__.__name__))
        return False
