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

STORY_TYPES = ["regulation_policy", "standards_methodology", "data_research", "notable_corporate",
               "routine_company", "vendor_marketing", "opinion"]
# Story types the AI screen removes from the digest.
DROP_TYPES = {"routine_company", "vendor_marketing", "opinion"}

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
- "story_type": one of
    "regulation_policy"      a law, regulation, standard or government policy is proposed, adopted, changed, delayed or challenged
    "standards_methodology"  accounting methods, emission factors, standards guidance, target-setting rules
    "data_research"          official statistics, national inventories, research or market data from a credible body
    "notable_corporate"      a company action with wider significance: a first-of-its-kind deal, a major target change, \
a large emitter's strategy shift, litigation, enforcement
    "routine_company"        an individual company's financing, fund, loan, partnership, hire or deal with no wider significance
    "vendor_marketing"       a product, software, service or event launch promoting a vendor
    "opinion"                commentary, op-eds, viewpoints, advocacy or sponsored content rather than reporting
- "category": the single best category key from the list above
- "summary": what happened, 25-45 words
- "why_it_matters": the practical consequence for a company's emissions accounting, \
decarbonisation or disclosure team, max 30 words
- "impact": "high" (binding rule or policy adopted, changed, delayed or struck down), \
"medium" (consultation, draft, guidance, significant report), or "low" (commentary, events, company news)

Record your answer with the record_summaries tool, one entry per story.

Stories:
{items}"""

NOTES_PROMPT = """Here are this week's summarised stories, grouped by category:
{groups}

Write:
- "editor_note": 2-3 sentences naming the week's most important development(s) across all categories
- "category_notes": for each category key that has stories, one sentence on the main theme

Record your answer with the record_notes tool."""


def _truncate_words(text: str, n: int) -> str:
    words = text.split()
    return text if len(words) <= n else " ".join(words[:n]) + "…"


def _json(text: str) -> dict:
    """Pull the JSON object out of a text reply, even if the model wrapped it in prose or a code fence."""
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        first, last = text.find("{"), text.rfind("}")
        if first == -1 or last <= first:
            raise ValueError(f"no JSON object in reply: {text[:200]!r}")
        return json.loads(text[first:last + 1])


# The model returns its answer by "calling" one of these tools. The API checks the
# structure, so the reply can't drift into prose the way free text can.
ITEMS_TOOL = {
    "name": "record_summaries",
    "description": "Record the summary, category and impact for every story.",
    "input_schema": {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "category": {"type": "string"},
                "summary": {"type": "string"},
                "why_it_matters": {"type": "string"},
                "impact": {"type": "string", "enum": ["high", "medium", "low"]},
                "story_type": {"type": "string", "enum": STORY_TYPES},
            },
            "required": ["id", "story_type", "category", "summary", "why_it_matters", "impact"],
        }}},
        "required": ["items"],
    },
}

NOTES_TOOL = {
    "name": "record_notes",
    "description": "Record the editor's note and one theme line per category.",
    "input_schema": {
        "type": "object",
        "properties": {
            "editor_note": {"type": "string"},
            "category_notes": {"type": "object", "additionalProperties": {"type": "string"}},
        },
        "required": ["editor_note", "category_notes"],
    },
}


# ---------- without AI ----------

def rules_summary_note(items: list[Item], labels: dict[str, str]) -> str:
    """A plain editor's note built from counts (doesn't touch the items)."""
    if not items:
        return "A quiet week: nothing new passed the relevance filter."
    counts = Counter(it.category for it in items)
    top = " and ".join(labels.get(k, k) for k, _ in counts.most_common(2))
    highs = sum(1 for it in items if it.impact == "high")
    return (f"{len(items)} relevant updates this week, mostly on {top}. "
            f"{highs} flagged as potentially high impact.")


def rules_summary(items: list[Item], labels: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Feed text as the summary, for when no AI is available."""
    for it in items:
        it.summary = _truncate_words(it.description, 40) if it.description else ""
        it.why_it_matters = ""
        it.summarised_by = "rules"
    return rules_summary_note(items, labels), {}


# ---------- with AI ----------

def _ask(client, model: str, prompt: str, max_tokens: int, tool: dict) -> dict:
    msg = client.messages.create(
        model=model, max_tokens=max_tokens, system=SYSTEM,
        tools=[tool], tool_choice={"type": "tool", "name": tool["name"]},
        messages=[{"role": "user", "content": prompt}],
    )
    for block in msg.content:
        if getattr(block, "type", "") == "tool_use" and isinstance(getattr(block, "input", None), dict):
            return block.input
    # Fallback: some setups answer in text; dig the JSON out of it.
    return _json("".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text"))


def llm_summary(items: list[Item], labels: dict[str, str], descriptions: dict[str, str],
                model: str | None = None) -> tuple[str, dict[str, str], int]:
    """Returns (editor_note, category_notes, number of stories the AI summarised)."""
    import anthropic  # imported here so the no-key path needs no SDK

    model = model or os.environ.get("RADAR_MODEL") or DEFAULT_MODEL
    client = anthropic.Anthropic()
    cats = "\n".join(f"- {k}: {labels[k]} — {descriptions.get(k, '')}" for k in labels)

    # 1) one summary per story. A failed batch falls back to feed text; the others still count.
    done = 0
    for start in range(0, len(items), BATCH):
        chunk = items[start:start + BATCH]
        for it in chunk:
            it.summary = _truncate_words(it.description, 40)
        payload = [{"id": it.id, "title": it.title, "publisher": it.publisher,
                    "description": _truncate_words(it.description, 80),
                    "suggested_category": it.category} for it in chunk]
        try:
            data = _ask(client, model, ITEMS_PROMPT.format(categories=cats, items=json.dumps(payload, indent=1)),
                        8000, ITEMS_TOOL)
        except Exception as exc:
            log.warning("AI summaries failed for stories %d-%d: %s", start + 1, start + len(chunk), exc)
            continue
        by_id = {d.get("id"): d for d in data.get("items", []) if isinstance(d, dict)}
        for it in chunk:
            d = by_id.get(it.id)
            if not d or not d.get("summary"):
                continue
            it.summary = d["summary"]
            it.why_it_matters = d.get("why_it_matters", "")
            if d.get("impact") in ("high", "medium", "low"):
                it.impact = d["impact"]
            if d.get("category") in labels:  # only accept a category that exists
                it.category = d["category"]
            if d.get("story_type") in STORY_TYPES:
                it.story_type = d["story_type"]
            it.summarised_by = model
            done += 1
    if not done:
        raise RuntimeError("the AI returned no usable summaries")

    # 2) editor's note + one line per category (optional extras: a failure here keeps the summaries)
    kept = [it for it in items if it.story_type not in DROP_TYPES]
    groups: dict[str, list[str]] = {}
    for it in kept:
        groups.setdefault(it.category, []).append(f"[{it.impact}] {it.title}: {it.summary}")
    try:
        data = _ask(client, model, NOTES_PROMPT.format(groups=json.dumps(groups, indent=1)), 2000, NOTES_TOOL)
        notes = {k: v for k, v in (data.get("category_notes") or {}).items() if k in labels and k in groups}
        note = data.get("editor_note", "")
    except Exception as exc:
        log.warning("AI editor's note failed: %s", exc)
        note, notes = rules_summary_note(kept, labels), {}
    log.info("AI summarised %d of %d stories with %s", done, len(items), model)
    return note or rules_summary_note(kept, labels), notes, done


def summarise(items: list[Item], labels: dict[str, str], descriptions: dict[str, str],
              use_llm: bool) -> tuple[str, dict[str, str], str]:
    """Returns (editor_note, category_notes, method).

    method is "llm" (AI summaries), "rules" (no key set) or "llm_failed" (key set, AI call failed).
    """
    if not items:
        note, notes = rules_summary(items, labels)
        return note, notes, "rules"
    if use_llm and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            note, notes, _ = llm_summary(items, labels, descriptions)
            return note, notes, "llm"
        except Exception as exc:
            log.warning("AI summary failed, using feed text instead: %s", exc)
            note, notes = rules_summary(items, labels)
            return note, notes, "llm_failed"
    note, notes = rules_summary(items, labels)
    return note, notes, "rules"
