"""Plain-language definitions of recurring terms (config/glossary.yaml), matched to each story.

One shared list keeps the wording the same every week and lets a person check it, instead of
the AI writing a new definition each time. A term with a `guide` links to that Carbon Concepts
101 guide, and can reuse the guide's own one-line summary as its definition.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

MAX_PER_STORY = 4


def _pattern(phrases: list[str]) -> re.Pattern | None:
    """Whole words or phrases, with an optional plural. All-capital entries (CBAM) match only in capitals."""
    exact, loose = [], []
    for p in phrases:
        p = str(p).strip()
        if p:
            (exact if re.sub(r"[^A-Za-z]", "", p).isupper() else loose).append(re.escape(p))
    parts = []
    if exact:
        parts.append(r"(?-i:" + "|".join(exact) + ")")
    if loose:
        parts.append("|".join(loose))
    return re.compile(r"(?<![\w-])(?:" + "|".join(parts) + r")(?:s|es)?(?![\w])", re.I) if parts else None


def load(root: Path) -> list[dict]:
    """The glossary as [{"term", "plain", "link", "guide", "re"}], in the file's order. Empty if there is none."""
    path = root / "config" / "glossary.yaml"
    if not path.exists():
        return []
    try:
        rows = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("terms") or []
    except yaml.YAMLError as exc:
        log.warning("Skipping the glossary: config/glossary.yaml is not valid YAML (%s)", exc)
        return []
    from .explainers import load as load_guides  # imported here: explainers imports render
    guides = {e.slug: e for e in load_guides(root / "content" / "explainers")}
    out = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("term"):
            log.warning("Skipping glossary entry %r: it needs a term", row)
            continue
        guide = guides.get(str(row.get("guide") or ""))
        if row.get("guide") and not guide:
            log.warning("Glossary term %r: guide %r not found in content/explainers", row["term"], row["guide"])
        plain = " ".join(str(row.get("plain") or (guide.short if guide else "")).split())
        rx = _pattern(row.get("match") or [row["term"]])
        if not plain or not rx:
            log.warning("Skipping glossary term %r: it needs a plain definition (or a guide) and words to match", row["term"])
            continue
        out.append({"term": str(row["term"]), "plain": plain, "re": rx,
                    "link": f"explainers.html#{guide.slug}" if guide else "",
                    "guide": guide.title if guide else ""})
    return out


def terms_in(text: str, glossary: list[dict], limit: int = MAX_PER_STORY) -> list[int]:
    """Positions in the glossary of the terms the text uses, in glossary order, at most `limit`."""
    return [n for n, g in enumerate(glossary) if g["re"].search(text or "")][:limit]
