"""Rule-based relevance scoring, impact rating and de-duplication.

Kept deliberately transparent: every score can be traced back to the keywords
that produced it (stored on Item.matched), so the output is auditable.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import Item


def _pattern(phrase: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", re.IGNORECASE)


class Classifier:
    def __init__(self, config: dict):
        self.min_score = int(config.get("min_score", 3))
        self.topics = {
            key: {**t, "_patterns": [(kw, _pattern(str(kw))) for kw in t["keywords"]]}
            for key, t in config["topics"].items()
        }
        sig = config.get("impact_signals", {})
        self.high = [_pattern(str(w)) for w in sig.get("high", [])]
        self.medium = [_pattern(str(w)) for w in sig.get("medium", [])]

    def classify(self, item: Item) -> Item:
        text = f"{item.title} {item.description}"
        score, topics, juris, matched = 0, [], [], []
        for key, t in self.topics.items():
            hits = [kw for kw, p in t["_patterns"] if p.search(text)]
            if hits:
                # Headline matches count double: they signal the story is *about* this.
                title_hits = [kw for kw, p in t["_patterns"] if p.search(item.title)]
                score += t["weight"] * (len(set(hits)) + len(set(title_hits)))
                topics.append(key)
                if t["jurisdiction"] not in juris:
                    juris.append(t["jurisdiction"])
                matched.extend(hits)
        item.score, item.topics, item.jurisdictions = score, topics, juris
        item.matched = sorted(set(matched), key=str.lower)
        if any(p.search(text) for p in self.high):
            item.impact = "high"
        elif any(p.search(text) for p in self.medium):
            item.impact = "medium"
        else:
            item.impact = "low"
        return item

    def is_relevant(self, item: Item) -> bool:
        return item.score >= self.min_score


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower())


def dedupe(items: list[Item], threshold: float = 0.82) -> list[Item]:
    """Collapse the same story reported by several feeds.

    Keeps the copy from the most trusted source (lowest trust number), then the earliest.
    """
    ordered = sorted(items, key=lambda i: (i.trust, i.published))
    kept: list[Item] = []
    seen_links: set[str] = set()
    for it in ordered:
        if it.link and it.link in seen_links:
            continue
        nt = _norm_title(it.title)
        if any(SequenceMatcher(None, nt, _norm_title(k.title)).ratio() >= threshold for k in kept):
            continue
        kept.append(it)
        seen_links.add(it.link)
    return kept


IMPACT_RANK = {"high": 0, "medium": 1, "low": 2}


def rank(items: list[Item]) -> list[Item]:
    """High-impact first, then relevance, then source trust, then newest."""
    return sorted(items, key=lambda i: (IMPACT_RANK[i.impact], -i.score, i.trust, -i.published.timestamp()))
