"""Builds small, made-up RSS feeds (dated relative to today) for tests and offline demos.

The headlines are invented test data, not real news.
Run directly to write them to tests/fixtures/:  python tests/sample_feeds.py
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

# (feed file slug, [(days_ago, title, description, link)])
FEEDS = {
    "esg-today": [
        (1, "Example Commission adopts delay to ESRS reporting timeline for wave-two companies",
         "Sample item: the delegated act postpones first reporting for large non-listed companies.",
         "https://example.org/esrs-delay"),
        (2, "Example retailer launches recycled packaging line",
         "Sample item: a consumer brand announces new packaging.",
         "https://example.org/packaging"),
        (3, "Example board opens consultation on Scope 3 emission factor guidance",
         "Sample item: proposals cover spend-based emission factors and supplier-specific data under the GHG Protocol.",
         "https://example.org/scope3-consult"),
        (12, "Old story outside the look-back window about CSRD",
         "Sample item: should be filtered out by date.", "https://example.org/old"),
    ],
    "xbrl-international-issb": [
        (2, "Example country makes ISSB-aligned IFRS S2 reporting mandatory from 2028",
         "Sample item: the regulator adopted climate disclosure rules based on IFRS S2.",
         "https://example.org/issb-mandatory"),
    ],
    "news-us-climate-disclosure": [
        (1, "CARB approves SB 253 Scope 3 reporting regulation - Example Wire",
         "", "https://example.org/carb-sb253"),
        # near-duplicate of the ESRS story above, from a lower-trust source
        (1, "Example Commission adopts delay to ESRS reporting timeline for wave two companies - Example Daily",
         "", "https://example.org/esrs-delay-copy"),
    ],
    "news-sbti-ghg-protocol": [
        (4, "SBTi publishes draft net-zero standard revision for comment - Example Times",
         "", "https://example.org/sbti-draft"),
    ],
}


def _rss(title: str, entries: list[tuple], now: datetime) -> str:
    items = "".join(
        f"<item><title>{escape(t)}</title><link>{escape(l)}</link>"
        f"<description>{escape(d)}</description>"
        f"<pubDate>{format_datetime(now - timedelta(days=ago))}</pubDate><guid>{escape(l)}</guid></item>"
        for ago, t, d, l in entries)
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            f"<title>{escape(title)}</title><link>https://example.org</link>"
            f"<description>test</description>{items}</channel></rss>")


def write(folder: Path, now: datetime | None = None) -> Path:
    now = now or datetime.now(timezone.utc)
    folder.mkdir(parents=True, exist_ok=True)
    for slug, entries in FEEDS.items():
        (folder / f"{slug}.xml").write_text(_rss(slug, entries, now), encoding="utf-8")
    return folder


if __name__ == "__main__":
    print(write(Path(__file__).parent / "fixtures"))
