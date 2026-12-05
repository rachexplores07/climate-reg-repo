"""Command line entry point:  python -m radar [options]"""
from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .classify import Classifier, dedupe, rank
from .fetch import fetch_all
from .notify import send_telegram
from .render import week_id, write_outputs
from .state import SeenStore
from .summarise import summarise

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the weekly Climate Reg Radar digest.")
    ap.add_argument("--days", type=int, default=7, help="look-back window in days (default 7)")
    ap.add_argument("--max-items", type=int, default=30, help="cap on items in the digest")
    ap.add_argument("--no-llm", action="store_true", help="skip Claude even if a key is set")
    ap.add_argument("--fixtures", type=Path, help="read feeds from this folder instead of the web")
    ap.add_argument("--root", type=Path, default=ROOT, help="project folder (config/, docs/, data/)")
    ap.add_argument("--ignore-seen", action="store_true", help="include items already reported")
    ap.add_argument("--no-notify", action="store_true", help="don't send to Telegram")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("radar")
    now = datetime.now(timezone.utc)

    sources = yaml.safe_load((args.root / "config/sources.yaml").read_text())["sources"]
    topic_cfg = yaml.safe_load((args.root / "config/topics.yaml").read_text())
    labels = {k: v["label"] for k, v in topic_cfg["topics"].items()}

    raw = fetch_all(sources, args.days, args.fixtures)
    clf = Classifier(topic_cfg)
    relevant = [i for i in map(clf.classify, raw) if clf.is_relevant(i)]
    unique = dedupe(relevant)

    store = SeenStore(args.root / "data/seen.json")
    fresh = unique if args.ignore_seen else [i for i in unique if i.id not in store]
    items = rank(fresh)[: args.max_items]
    log.info("fetched %d → relevant %d → unique %d → new %d → kept %d",
             len(raw), len(relevant), len(unique), len(fresh), len(items))

    note, method = summarise(items, labels, use_llm=not args.no_llm)
    items = rank(items)  # impact may have been refined by the LLM

    week = week_id(now)
    paths = write_outputs(args.root, week, note, items, labels, method, now)
    for it in items:
        store.add(it.id, now)
    store.save(now)
    for k, p in paths.items():
        log.info("wrote %-10s %s", k, p.relative_to(args.root))

    if not args.no_notify:
        send_telegram(week, note, items)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
