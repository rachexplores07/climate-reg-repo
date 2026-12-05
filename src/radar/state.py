"""Remembers which stories were already reported, so each digest only shows new ones."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path


class SeenStore:
    def __init__(self, path: Path, keep_days: int = 120):
        self.path, self.keep_days = path, keep_days
        self.seen: dict[str, str] = {}
        if path.exists():
            self.seen = json.loads(path.read_text(encoding="utf-8"))

    def __contains__(self, item_id: str) -> bool:
        return item_id in self.seen

    def add(self, item_id: str, when: datetime) -> None:
        self.seen.setdefault(item_id, when.date().isoformat())

    def save(self, now: datetime) -> None:
        cutoff = (now - timedelta(days=self.keep_days)).date().isoformat()
        self.seen = {k: v for k, v in self.seen.items() if v >= cutoff}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.seen, indent=0, sort_keys=True), encoding="utf-8")
