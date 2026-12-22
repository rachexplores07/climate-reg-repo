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
BATCH = 20  # stories per request, to keep each reply well within the output limit
RETRY_BATCH = 8  # stories the AI skipped get one more try, in smaller requests
THIN_WORDS = 25  # a feed description shorter than this is "headline only": look the story up
MAX_LOOKUPS = 40  # cap on web look-ups per run, to bound cost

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
- "summary": 45-80 words covering what happened, who is involved, where, the key figures or \
dates, and what happens next (a deadline, vote, consultation close or entry into force). Use every \
concrete fact the description gives; leave out a point only if the input does not say it. Do not \
write about the input itself (never "the description is empty" or similar)
- "key_points": up to 5 short bullet points (max 20 words each) with the concrete specifics \
behind the summary: figures, dates and deadlines, who is covered or affected, scope or thresholds, \
and the next step. Only facts stated in the input; give fewer points, or none, when the input has \
fewer facts. Never pad, repeat the summary, or note what is missing
- "why_it_matters": the practical consequence for a company's emissions accounting, \
decarbonisation or disclosure team, max 35 words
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
                "key_points": {"type": "array", "items": {"type": "string"}},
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


def _records(data: dict) -> list[dict]:
    """The list of per-story answers. Some replies send it as a JSON string instead of a list."""
    rows = data.get("items", []) if isinstance(data, dict) else []
    if isinstance(rows, str):
        try:
            rows = json.loads(rows)
        except json.JSONDecodeError:
            rows = _json(rows).get("items", []) if "{" in rows else []
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _summarise_chunk(client, model: str, cats: str, chunk: list[Item], labels: dict[str, str]) -> int:
    """Ask for one summary per story in `chunk`; returns how many came back usable."""
    payload = [{"id": it.id, "title": it.title, "publisher": it.publisher,
                "published": it.published.strftime("%Y-%m-%d"),
                "description": _truncate_words(it.description, 160),
                "suggested_category": it.category} for it in chunk]
    data = _ask(client, model, ITEMS_PROMPT.format(categories=cats, items=json.dumps(payload, indent=1)),
                16000, ITEMS_TOOL)
    by_id = {d.get("id"): d for d in _records(data)}
    done = 0
    for it in chunk:
        d = by_id.get(it.id)
        if not d or not d.get("summary"):
            continue
        it.summary = d["summary"]
        it.why_it_matters = d.get("why_it_matters", "")
        pts = d.get("key_points")
        it.key_points = [str(x).strip() for x in pts if str(x).strip()][:5] if isinstance(pts, list) else []
        if d.get("impact") in ("high", "medium", "low"):
            it.impact = d["impact"]
        if d.get("category") in labels:  # only accept a category that exists
            it.category = d["category"]
        if d.get("story_type") in STORY_TYPES:
            it.story_type = d["story_type"]
        it.summarised_by = model
        done += 1
    return done


def llm_summary(items: list[Item], labels: dict[str, str], descriptions: dict[str, str],
                model: str | None = None) -> tuple[str, dict[str, str], int]:
    """Returns (editor_note, category_notes, number of stories the AI summarised)."""
    import anthropic  # imported here so the no-key path needs no SDK

    model = model or os.environ.get("RADAR_MODEL") or DEFAULT_MODEL
    client = anthropic.Anthropic()
    cats = "\n".join(f"- {k}: {labels[k]} — {descriptions.get(k, '')}" for k in labels)

    # 1) one summary per story. A failed batch falls back to feed text; the others still count.
    for it in items:
        it.summary = _truncate_words(it.description, 40)
    done = 0
    for start in range(0, len(items), BATCH):
        chunk = items[start:start + BATCH]
        try:
            got = _summarise_chunk(client, model, cats, chunk, labels)
        except Exception as exc:
            log.warning("AI summaries failed for stories %d-%d: %s", start + 1, start + len(chunk), exc)
            continue
        if got < len(chunk):
            log.warning("AI summarised %d of %d stories in batch %d-%d", got, len(chunk), start + 1, start + len(chunk))
        done += got
    # 1b) one more try, in smaller requests, for every story the AI skipped or a failed batch lost
    missing = [it for it in items if not it.ai_summary]
    if missing and done:
        log.info("Retrying AI summaries for %d stories", len(missing))
        for start in range(0, len(missing), RETRY_BATCH):
            chunk = missing[start:start + RETRY_BATCH]
            try:
                done += _summarise_chunk(client, model, cats, chunk, labels)
            except Exception as exc:
                log.warning("AI summary retry failed for %d stories: %s", len(chunk), exc)
        left = sum(1 for it in items if not it.ai_summary)
        if left:
            log.warning("%d stories kept their feed text after the retry", left)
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


# ---------- filling in headline-only stories ----------

LOOKUP_PROMPT = """Find this news article on the web and report what it says.

Headline: {title}
Publisher: {publisher}
Published: {date}

Search for this exact article on the publisher's own website. Use only text the publisher \
makes freely available to every reader: if the article is for subscribers only, use only its \
public headline and standfirst. Never use cached, archived, syndicated or copied versions. Then write up to 250 words of plain facts from it: what happened, who is \
involved and affected, where, every figure, threshold and date it gives, and what happens next. \
Write less when the article says less. No opinion, no background from elsewhere, and \
no remarks about your search. If you cannot find this same story, reply only NOT_FOUND."""


def _lookup(client, model: str, it: Item) -> str:
    """Facts about one story from the web, or "" if the same story wasn't found."""
    # Only the publisher's own site: no archives, caches, aggregators or republished copies.
    search = {"type": "web_search_20260318", "name": "web_search", "max_uses": 3,
              "allowed_domains": [it.domain]}
    messages = [{"role": "user", "content": LOOKUP_PROMPT.format(
        title=it.title, publisher=it.publisher, date=it.published.strftime("%d %B %Y"))}]
    extra: dict = {}
    for _ in range(3):  # a long search can pause; send it back to let the server finish
        msg = client.messages.create(model=model, max_tokens=4000, tools=[search], messages=messages, **extra)
        if getattr(msg, "stop_reason", "") != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": msg.content}]
        container = getattr(msg, "container", None)
        if getattr(container, "id", None):
            extra = {"container": container.id}
    # The answer is the text after the last search result (anything earlier is "Let me search...").
    blocks = list(msg.content)
    last = max((n for n, b in enumerate(blocks) if getattr(b, "type", "") == "web_search_tool_result"), default=-1)
    if last < 0:
        return ""  # it never searched, so the reply can only come from the headline
    text = " ".join(getattr(b, "text", "") for b in blocks[last + 1:] if getattr(b, "type", "") == "text").strip()
    return "" if not text or "NOT_FOUND" in text else " ".join(text.split())


def _needs_details(desc: str) -> bool:
    """Headline only, very short, or cut off by the feed ("... […]", "Read more")."""
    d = desc.strip()
    return (len(d.split()) < THIN_WORDS or d.endswith(("…", "...", "[…]", "[...]"))
            or d.lower().endswith(("read more", "continue reading")))


def _on(domain: str, domains: list[str]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in domains)


def add_details(items: list[Item], model: str | None = None, paywalled: list[str] | None = None) -> int:
    """Look up stories whose feed gave only a headline (most Google News results), so the
    summary has facts to work from. Needs ANTHROPIC_API_KEY and web search enabled for the
    API organisation. Returns how many stories were filled in; failures leave the story as it was."""
    # Never for subscription publishers, and never without the publisher's site to search within.
    thin = [it for it in items if _needs_details(it.description) and it.domain
            and not _on(it.domain, paywalled or [])]
    if not thin or not os.environ.get("ANTHROPIC_API_KEY"):
        return 0
    import anthropic

    model = model or os.environ.get("RADAR_MODEL") or DEFAULT_MODEL
    client = anthropic.Anthropic()
    found = failed = 0
    for it in thin[:MAX_LOOKUPS]:
        try:
            text = _lookup(client, model, it)
        except Exception as exc:
            failed += 1
            log.warning("Look-up failed for %r: %s", it.title[:60], exc)
            if failed >= 3 and not found:
                log.warning("Stopping look-ups after 3 failures in a row (check the API key, and that web "
                            "search is enabled for the API organisation)")
                break
            continue
        if text:
            it.description = (it.description + " " + text).strip() if it.description else text
            found += 1
    log.info("Filled in %d of %d headline-only stories from the web", found, len(thin))
    return found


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
