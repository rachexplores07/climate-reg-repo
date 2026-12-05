"""Builds small, made-up RSS feeds (dated relative to today) for tests and offline demos.

The headlines are invented test data, not real news.
Run directly to write them to tests/fixtures/:  python tests/sample_feeds.py
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

# feed slug -> [(days_ago, title, description, link, (publisher_url, publisher_name) or None)]
FEEDS = {
    "esg-today": [
        (1, "Example Commission adopts delay to ESRS reporting timeline for wave-two companies",
         "Sample item: the delegated act postpones first CSRD reporting for large non-listed companies.",
         "https://example.org/esrs-delay", None),
        (2, "IFS Launches New Solution to Manage Sustainability Data",
         "Sample item: vendor announcement about carbon accounting software for Scope 3.",
         "https://example.org/vendor", None),
        (2, "Example retailer launches recycled packaging line",
         "Sample item: a consumer brand announces new packaging.", "https://example.org/packaging", None),
        (12, "Old story outside the look-back window about CSRD",
         "Sample item: should be filtered out by date.", "https://example.org/old", None),
    ],
    "carbon-brief": [
        (2, "Example standard-setter opens consultation on Scope 3 emission factors",
         "Sample item: proposals under the GHG Protocol cover spend-based emission factors and supplier data.",
         "https://example.org/scope3-consult", None),
        (3, "Example country publishes national greenhouse gas inventory showing emissions fell 4%",
         "Sample item: the government's official figures show lower power-sector emissions.",
         "https://example.org/inventory", None),
    ],
    "canary-media": [
        (1, "Example steelmaker signs power purchase agreement to decarbonise plant",
         "Sample item: the PPA supplies renewable electricity for an electric arc furnace.",
         "https://example.org/steel-ppa", None),
    ],
    "xbrl-international-issb": [
        (2, "Example country makes ISSB-aligned IFRS S2 reporting mandatory from 2028",
         "Sample item: the regulator adopted climate disclosure rules based on IFRS S2.",
         "https://example.org/issb-mandatory", None),
    ],
    "news-carbon-markets": [
        (1, "EU approves CBAM default values for steel imports - Example Reuters",
         "", "https://news.example/cbam", ("https://www.reuters.com", "Reuters")),
        (1, "Carbon credits are a scam, says anonymous blog - Random Blog",
         "", "https://news.example/blog", ("https://random-blog.example", "Random Blog")),
    ],
    "news-national-policy-reports": [
        (2, "Government minister resigns over budget row - Example Times",
         "", "https://news.example/resign", ("https://www.ft.com", "Financial Times")),
        (3, "Example government submits new NDC with 2035 emissions target - Example Guardian",
         "", "https://news.example/ndc", ("https://www.theguardian.com", "The Guardian")),
    ],
    "news-reporting-regulation": [
        # near-duplicate of the ESRS story above, from a lower-trust source
        (1, "Example Commission adopts delay to ESRS reporting timeline for wave two companies - Example Daily",
         "", "https://news.example/esrs-copy", ("https://www.politico.eu", "Politico Europe")),
    ],
}


def _rss(title: str, entries: list[tuple], now: datetime) -> str:
    def item(ago, t, d, l, src):
        s = f"<source url={quoteattr(src[0])}>{escape(src[1])}</source>" if src else ""
        return (f"<item><title>{escape(t)}</title><link>{escape(l)}</link>"
                f"<description>{escape(d)}</description>{s}"
                f"<pubDate>{format_datetime(now - timedelta(days=ago))}</pubDate><guid>{escape(l)}</guid></item>")
    items = "".join(item(*e) for e in entries)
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
