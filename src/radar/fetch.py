"""Read RSS/Atom and Google News feeds into Item objects."""
from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import feedparser

from .models import Item

log = logging.getLogger(__name__)

USER_AGENT = "climate-reg-radar/1.0 (+https://github.com/)"
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def google_news_url(query: str, days: int) -> str:
    q = quote_plus(f"{query} when:{days}d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def clean_text(raw: str) -> str:
    text = html.unescape(_TAG_RE.sub(" ", raw or ""))
    return _WS_RE.sub(" ", text).strip()


def _published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


def parse_feed(parsed, source: dict, since: datetime) -> list[Item]:
    items: list[Item] = []
    is_gnews = source.get("type") == "google_news"
    for e in parsed.entries:
        when = _published(e)
        if when is None or when < since:
            continue
        title = clean_text(e.get("title", ""))
        publisher = source["name"]
        domain = host(e.get("link", ""))
        if is_gnews:
            # Google News titles look like "Headline - Publisher", and each entry carries
            # <source url="https://publisher-site">Publisher</source>.
            src = e.get("source", {})
            if isinstance(src, dict):
                publisher = src.get("title") or publisher
                domain = host(src.get("href", ""))
            if " - " in title:
                title, tail = title.rsplit(" - ", 1)
                publisher = publisher if publisher != source["name"] else tail
        desc = clean_text(e.get("summary", ""))
        if is_gnews:
            desc = ""  # Google News descriptions just repeat the headline
        items.append(Item(
            title=title,
            link=e.get("link", ""),
            source=source["name"],
            publisher=publisher,
            published=when,
            description=desc,
            trust=int(source.get("trust", 3)),
            domain=domain,
            vetted_feed=not is_gnews,
        ))
    return items


def host(url: str) -> str:
    h = urlparse(url or "").hostname or ""
    return h.lower().removeprefix("www.")


def is_reputable(item: Item, approved_domains: list[str]) -> bool:
    """Direct feeds are hand-picked in sources.yaml; search results must come from an approved domain."""
    if item.vetted_feed:
        return True
    d = item.domain
    return bool(d) and any(d == a or d.endswith("." + a) for a in approved_domains)


def fetch_all(sources: list[dict], days: int, fixtures: Path | None = None) -> list[Item]:
    """Fetch every source. A failing feed is logged and skipped, never fatal.

    With `fixtures`, reads <fixtures>/<slug>.xml instead of the network (for tests and demos).
    """
    since = datetime.now(timezone.utc) - timedelta(days=days)
    out: list[Item] = []
    for s in sources:
        try:
            if fixtures is not None:
                path = fixtures / f"{slug(s['name'])}.xml"
                if not path.exists():
                    continue
                parsed = feedparser.parse(path.read_bytes())
            else:
                url = google_news_url(s["query"], days) if s["type"] == "google_news" else s["url"]
                parsed = feedparser.parse(url, agent=USER_AGENT)
            if parsed.bozo and not parsed.entries:
                raise ValueError(parsed.get("bozo_exception", "unreadable feed"))
            got = parse_feed(parsed, s, since)
            log.info("%-45s %3d items", s["name"], len(got))
            out.extend(got)
        except Exception as exc:  # one bad feed should not stop the digest
            log.warning("Skipping %s: %s", s["name"], exc)
    return out


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
