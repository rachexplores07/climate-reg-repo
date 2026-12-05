"""Data model shared by every stage of the pipeline."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from datetime import datetime


@dataclass
class Item:
    title: str
    link: str
    source: str          # feed name from sources.yaml
    publisher: str       # outlet that wrote the story (differs from source for Google News)
    published: datetime  # always timezone-aware UTC
    description: str     # plain text from the feed
    trust: int = 3

    # Filled in by classify.py
    topics: list[str] = field(default_factory=list)
    jurisdictions: list[str] = field(default_factory=list)
    score: int = 0
    impact: str = "low"          # low / medium / high
    matched: list[str] = field(default_factory=list)

    # Filled in by summarise.py
    summary: str = ""
    why_it_matters: str = ""
    summarised_by: str = "rules"  # "rules" or the model name

    @property
    def id(self) -> str:
        """Stable id so the same story is never reported twice across weeks."""
        key = (self.link or self.title).strip().lower()
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["published"] = self.published.isoformat()
        d["id"] = self.id
        return d
