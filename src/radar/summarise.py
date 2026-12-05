"""AI summaries: one per story, one per category, and an editor's note for the week.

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
BATCH = 25  # stories per request, to keep each reply well within the output limit

SYSTEM = """You are an analyst writing a weekly briefing for corporate greenhouse-gas \
accounting and decarbonisation practitioners (Scope 1/2/3 inventories, emission factors, \
target setting, transition plans, disclosure under CSRD/ESRS, ISSB and California SB 253/261).
Write in your own words; never copy sentences from the input. Be factual and neutral. \
Base every statement only on the headline and description you are given. If they are too \
thin to say what changed, say so briefly rather than guessing or adding outside facts."""

ITEMS_PROMPT = """Categories:
{categories}

For each story return:
- "id": copied from the input
- "category": the single best category key from the list above
- "summary": what happened, 25-45 words
- "why_it_matters": the practical consequence for a company's emissions accounting, \
decarbonisation or disclosure team, max 30 words
- "impact": "high" (binding rule or policy adopted, changed, delayed or struck down), \
"medium" (consultation, draft, guidance, significant report), or "low" (commentary, events, company news)

Reply with JSON only: {{"items": [ ... ]}}

Stories:
{items}"""

NOTES_PROMPT = """Here are this week's summarised stories, grouped by category:
{groups}

Write:
- "editor_note": 2-3 sentences naming the week's most important development(s) across all categories
- "category_notes": for each category key that has stories, one sentence on the main theme

Reply with JSON only: {{"editor_note": "...", "category_notes": {{"<category key>": "..."}}}}"""


def _truncate_words(text: str, n: int) -> str:
    words = text.split()
    return text if len(words) <= n else " ".join(words[:n]) + "…"


def _json(text: str) -> dict:
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(text)


# ---------- without AI ----------

def rules_summary(items: list[Item], labels: dict[str, str]) -> tuple[str, dict[str, str]]:
    for it in items:
        it.summary = _truncate_words(it.description, 40) if it.description else ""
        it.why_it_matters = ""
        it.summarised_by = "rules"
    if not items:
        return "A quiet week: nothing new passed the relevance filter.", {}
    counts = Counter(it.category for it in items)
    top = " and ".join(labels[k] for k, _ in counts.most_common(2))
    highs = sum(1 for it in items if it.impact == "high")
    note = (f"{len(items)} relevant updates this week, mostly on {top}. "
            f"{highs} flagged as potentially high impact.")
    return note, {}


# ---------- with AI ----------

def _ask(client, model: str, prompt: str, max_tokens: int) -> dict:
    msg = client.messages.create(model=model, max_tokens=max_tokens, system=SYSTEM,
                                 messages=[{"role": "user", "content": prompt}])
    return _json("".join(b.text for b in msg.content if getattr(b, "type", "") == "text"))


def llm_summary(items: list[Item], labels: dict[str, str], descriptions: dict[str, str],
                model: str | None = None) -> tuple[str, dict[str, str]]:
    import anthropic  # imported here so the no-key path needs no SDK

    model = model or os.environ.get("RADAR_MODEL") or DEFAULT_MODEL
    client = anthropic.Anthropic()
    cats = "\n".join(f"- {k}: {labels[k]} — {descriptions.get(k, '')}" for k in labels)

    # 1) one summary per story
    for start in range(0, len(items), BATCH):
        chunk = items[start:start + BATCH]
        payload = [{"id": it.id, "title": it.title, "publisher": it.publisher,
                    "description": _truncate_words(it.description, 80),
                    "suggested_category": it.category} for it in chunk]
        data = _ask(client, model, ITEMS_PROMPT.format(categories=cats, items=json.dumps(payload, indent=1)), 6000)
        by_id = {d.get("id"): d for d in data.get("items", [])}
        for it in chunk:
            d = by_id.get(it.id)
            if not d:
                it.summary = _truncate_words(it.description, 40)
                continue
            it.summary = d.get("summary", "")
            it.why_it_matters = d.get("why_it_matters", "")
            if d.get("impact") in ("high", "medium", "low"):
                it.impact = d["impact"]
            if d.get("category") in labels:  # only accept a category that exists
                it.category = d["category"]
            it.summarised_by = model

    # 2) editor's note + one line per category
    groups = {}
    for it in items:
        groups.setdefault(it.category, []).append(f"[{it.impact}] {it.title}: {it.summary}")
    data = _ask(client, model, NOTES_PROMPT.format(groups=json.dumps(groups, indent=1)), 1500)
    notes = {k: v for k, v in (data.get("category_notes") or {}).items() if k in labels and k in groups}
    return data.get("editor_note", ""), notes


def summarise(items: list[Item], labels: dict[str, str], descriptions: dict[str, str],
              use_llm: bool) -> tuple[str, dict[str, str], str]:
    """Returns (editor_note, category_notes, method)."""
    if use_llm and items and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            note, notes = llm_summary(items, labels, descriptions)
            return note, notes, "llm"
        except Exception as exc:
            log.warning("AI summary failed, using feed text instead: %s", exc)
    note, notes = rules_summary(items, labels)
    return note, notes, "rules"
