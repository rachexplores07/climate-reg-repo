"""Command line entry point:  python -m radar [options]"""
from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .classify import Classifier, balance, dedupe
from .fetch import fetch_all, is_reputable
from .notify import send_telegram
from .render import week_id, write_outputs
from .state import SeenStore
from .summarise import DROP_TYPES, add_details, summarise

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the weekly The Climate Decoder digest.")
    ap.add_argument("--days", type=int, default=7, help="look-back window in days (default 7)")
    ap.add_argument("--max-items", type=int, default=40, help="cap on items in the digest")
    ap.add_argument("--per-category", type=int, default=10, help="cap on items per category")
    ap.add_argument("--no-llm", action="store_true", help="skip Claude even if a key is set")
    ap.add_argument("--fixtures", type=Path, help="read feeds from this folder instead of the web")
    ap.add_argument("--root", type=Path, default=ROOT, help="project folder (config/, docs/, data/)")
    ap.add_argument("--ignore-seen", action="store_true", help="include items already reported")
    ap.add_argument("--no-notify", action="store_true", help="don't send to Telegram")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("radar")
    now = datetime.now(timezone.utc)

    cfg = args.root / "config"
    sources = yaml.safe_load((cfg / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    topic_cfg = yaml.safe_load((cfg / "topics.yaml").read_text(encoding="utf-8"))
    pubs = yaml.safe_load((cfg / "publishers.yaml").read_text(encoding="utf-8"))
    approved, paywalled = pubs["domains"], pubs.get("paywalled") or []
    clf = Classifier(topic_cfg)
    labels = clf.labels
    descriptions = {k: c.get("description", "") for k, c in topic_cfg["categories"].items()}

    raw = fetch_all(sources, args.days, args.fixtures)
    reputable = [i for i in raw if is_reputable(i, approved)]
    rejected = sorted({i.domain or i.publisher for i in raw if not is_reputable(i, approved)})
    if rejected:
        log.info("Dropped %d items from publishers not on the approved list: %s",
                 len(raw) - len(reputable), ", ".join(rejected[:25]))
    excluded: list = []
    screened = []
    for it in reputable:
        reason = clf.exclusion(it)
        if reason:
            it.excluded = f"rule:{reason}"
            excluded.append(it)
        else:
            screened.append(it)
    relevant = [i for i in map(clf.classify, screened) if clf.is_relevant(i)]
    excluded = [i for i in excluded if clf.is_relevant(clf.classify(i))]  # only report ones that mattered
    unique = dedupe(relevant)

    store = SeenStore(args.root / "data/seen.json")
    fresh = unique if args.ignore_seen else [i for i in unique if i.id not in store]
    # Send a few extra stories to the AI screen, since some will be removed.
    candidates = balance(fresh, list(labels), int(args.max_items * 1.5), args.per_category + 4)

    if not args.no_llm:
        add_details(candidates, paywalled=paywalled)  # look up stories whose feed gave only a headline
    note, cat_notes, method = summarise(candidates, labels, descriptions, use_llm=not args.no_llm)
    for it in candidates:
        if it.story_type in DROP_TYPES:
            it.excluded = f"ai:{it.story_type}"
            excluded.append(it)
    items = balance([i for i in candidates if not i.excluded], list(labels), args.max_items, args.per_category)
    log.info("fetched %d → approved publishers %d → relevant %d → unique %d → new %d → screened %d → kept %d",
             len(raw), len(reputable), len(relevant), len(unique), len(fresh), len(candidates), len(items))
    for it in excluded:
        log.info("Excluded (%s): %s — %s", it.excluded, it.title, it.publisher)

    week = week_id(now)
    paths = write_outputs(args.root, week, note, cat_notes, items, labels, method, now, excluded)
    for it in items + [i for i in candidates if i.excluded]:
        store.add(it.id, now)
    store.save(now)
    for k, p in paths.items():
        log.info("wrote %-10s %s", k, p.relative_to(args.root))

    if not args.no_notify:
        send_telegram(week, note, items, labels)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
