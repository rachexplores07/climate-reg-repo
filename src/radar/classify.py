"""Rule-based categorisation, relevance scoring, impact rating and de-duplication.

Kept deliberately transparent: every decision can be traced back to the keywords
that produced it (stored on Item.matched and Item.scores), so the output is auditable.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import Item


def _pattern(phrase: str) -> re.Pattern:
    """Whole-word match. Keywords written in capitals (US, EU, SEC) are case-sensitive."""
    phrase = str(phrase)
    flags = 0 if (phrase.isupper() and any(c.isalpha() for c in phrase)) else re.IGNORECASE
    return re.compile(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", flags)


class Classifier:
    def __init__(self, config: dict):
        self.min_score = int(config.get("min_score", 3))
        self.categories = {
            key: {**c, "_patterns": [(str(kw), _pattern(kw)) for kw in c["keywords"]]}
            for key, c in config["categories"].items()
        }
        self.climate = [_pattern(w) for w in config.get("climate_terms", [])]
        self.jurisdictions = {
            name: [_pattern(w) for w in words] for name, words in config.get("jurisdictions", {}).items()
        }
        sig = config.get("impact_signals", {})
        self.high = [_pattern(w) for w in sig.get("high", [])]
        self.medium = [_pattern(w) for w in sig.get("medium", [])]
        ex = config.get("exclude", {}) or {}
        self.exclude = {reason: [re.compile(p, re.IGNORECASE) for p in ex.get(reason, [])]
                        for reason in ("vendor_marketing", "opinion")}
        self.exclude_links = [re.compile(p, re.IGNORECASE) for p in ex.get("link_patterns", [])]
        self.exclude_unless = [_pattern(w) for w in ex.get("unless", [])]

    def exclusion(self, item: Item) -> str | None:
        """Why this story should be left out (vendor marketing, opinion), or None to keep it."""
        if any(p.search(item.title) for p in self.exclude_unless):
            return None
        for reason, pats in self.exclude.items():
            if any(p.search(item.title) for p in pats):
                return reason
        if any(p.search(item.link) for p in self.exclude_links):
            return "opinion"
        return None

    @property
    def labels(self) -> dict[str, str]:
        return {k: c["label"] for k, c in self.categories.items()}

    def classify(self, item: Item) -> Item:
        text = f"{item.title} {item.description}"
        climate_context = any(p.search(text) for p in self.climate)
        scores, matched = {}, []
        for key, c in self.categories.items():
            if c.get("needs_climate_context") and not climate_context:
                continue
            hits = {kw for kw, p in c["_patterns"] if p.search(text)}
            if not hits:
                continue
            # A keyword in the headline counts double: it signals the story is *about* this.
            title_hits = {kw for kw, p in c["_patterns"] if p.search(item.title)}
            scores[key] = c["weight"] * (len(hits) + len(title_hits))
            matched.extend(hits)

        item.scores = scores
        item.score = sum(scores.values())
        # Ties go to the category listed first in topics.yaml.
        order = list(self.categories)
        item.category = max(scores, key=lambda k: (scores[k], -order.index(k))) if scores else ""
        item.matched = sorted(set(matched), key=str.lower)
        item.jurisdictions = [j for j, pats in self.jurisdictions.items() if any(p.search(text) for p in pats)]

        if any(p.search(text) for p in self.high):
            item.impact = "high"
        elif any(p.search(text) for p in self.medium):
            item.impact = "medium"
        else:
            item.impact = "low"
        return item

    def is_relevant(self, item: Item) -> bool:
        return bool(item.category) and item.score >= self.min_score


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


def balance(items: list[Item], categories: list[str], max_items: int, per_category: int) -> list[Item]:
    """Keep the best items overall while making sure no category crowds out the others."""
    ranked = rank(items)
    out, counts = [], {c: 0 for c in categories}
    for it in ranked:
        if counts.get(it.category, 0) < per_category:
            out.append(it)
            counts[it.category] = counts.get(it.category, 0) + 1
        if len(out) >= max_items:
            break
    return out
