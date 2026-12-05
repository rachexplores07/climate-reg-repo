"""Summaries and 'why it matters' notes.

Uses Claude when ANTHROPIC_API_KEY is set; otherwise falls back to the feed's
own description so the pipeline always produces a digest, for free.
"""
from __future__ import annotations

import json
import logging
import os
from collections import Counter

from .models import Item

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-5-5"

SYSTEM = """You are an analyst writing a weekly regulatory digest for corporate \
greenhouse-gas accounting and decarbonisation practitioners (Scope 1/2/3 inventories, \
target setting, disclosure under CSRD/ESRS, ISSB, California SB 253/261).
Write in your own words; never copy sentences from the input. Be factual and neutral. \
If the headline alone is too thin to say what changed, say so briefly rather than guessing."""

PROMPT = """For each item below return:
- "summary": what happened, max 35 words
- "why_it_matters": the practical consequence for a company's emissions accounting or \
disclosure team, max 30 words
- "impact": "high" (binding rule adopted, changed, delayed or struck down), "medium" \
(consultation, draft, guidance), or "low" (commentary, events, company news)

Then write "editor_note": 2-3 sentences naming the week's most important development(s).

Reply with JSON only, shaped as:
{{"items": [{{"id": "...", "summary": "...", "why_it_matters": "...", "impact": "..."}}], "editor_note": "..."}}

Items:
{items}"""


def _truncate_words(text: str, n: int) -> str:
    words = text.split()
    return text if len(words) <= n else " ".join(words[:n]) + "…"


def rules_summary(items: list[Item], topic_labels: dict[str, str]) -> str:
    for it in items:
        it.summary = _truncate_words(it.description, 40) if it.description else ""
        it.why_it_matters = ""
        it.summarised_by = "rules"
    if not items:
        return "A quiet week: nothing new passed the relevance filter."
    counts = Counter(t for it in items for t in it.topics)
    top = ", ".join(topic_labels[k] for k, _ in counts.most_common(2))
    highs = sum(1 for it in items if it.impact == "high")
    return (f"{len(items)} relevant updates this week, most of them on {top}. "
            f"{highs} flagged as potentially high impact.")


def llm_summary(items: list[Item], topic_labels: dict[str, str], model: str | None = None) -> str:
    import anthropic  # imported here so the no-key path needs no SDK

    model = model or os.environ.get("RADAR_MODEL", DEFAULT_MODEL)
    client = anthropic.Anthropic()
    payload = [
        {"id": it.id, "title": it.title, "publisher": it.publisher,
         "description": _truncate_words(it.description, 80),
         "topics": [topic_labels[t] for t in it.topics]}
        for it in items
    ]
    msg = client.messages.create(
        model=model,
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": PROMPT.format(items=json.dumps(payload, indent=1))}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
    text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)

    by_id = {d["id"]: d for d in data.get("items", [])}
    for it in items:
        d = by_id.get(it.id)
        if not d:
            it.summary = _truncate_words(it.description, 40)
            continue
        it.summary = d.get("summary", "")
        it.why_it_matters = d.get("why_it_matters", "")
        if d.get("impact") in ("high", "medium", "low"):
            it.impact = d["impact"]  # the model reads context the keyword rules can't
        it.summarised_by = model
    return data.get("editor_note", "")


def summarise(items: list[Item], topic_labels: dict[str, str], use_llm: bool) -> tuple[str, str]:
    """Returns (editor_note, method)."""
    if use_llm and items and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return llm_summary(items, topic_labels), "llm"
        except Exception as exc:
            log.warning("LLM summary failed, using rules instead: %s", exc)
    return rules_summary(items, topic_labels), "rules"
