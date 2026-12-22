"""Write the digest as Markdown + JSON per week, and one interactive web page (GitHub Pages).

The web page holds every week's stories, so visitors can filter by year, week and country.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from html import escape
from pathlib import Path

from .classify import rank
from .models import Item

log = logging.getLogger(__name__)

SITE_TITLE = "The Climate Decoder"
SITE_TAGLINE = "Climate rules and carbon ideas, in plain language"
BRIEFING_TITLE = "Weekly Radar"
IMPACT_LABEL = {"high": "High impact", "medium": "Watch", "low": "FYI"}

# Groups the country/region tags from config/topics.yaml into the page's Region dropdown.
# A tag that isn't listed here appears under "Other". Tags that are themselves regions
# (Asia-Pacific, Global) filter by region only and don't appear in the Country dropdown.
REGIONS = {
    "Europe": ["EU", "UK"],
    "North America": ["US", "Canada"],
    "Asia-Pacific": ["China", "India", "Japan", "Australia", "Asia-Pacific"],
    "Latin America": ["Brazil"],
    "Global": ["Global"],
}


def week_id(d: datetime) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def by_category(items: list[Item], labels: dict[str, str]) -> list[tuple[str, list[Item]]]:
    """Categories in the order of topics.yaml, items within each ranked by impact."""
    return [(k, rank([i for i in items if i.category == k])) for k in labels
            if any(i.category == k for i in items)]


# ---------- Markdown ----------

def to_markdown(week: str, note: str, cat_notes: dict[str, str], items: list[Item], labels: dict[str, str]) -> str:
    lines = [f"# {SITE_TITLE} · {BRIEFING_TITLE} — {week}", "", f"_{note}_", ""]
    for key, group in by_category(items, labels):
        lines += [f"## {labels[key]} ({len(group)})", ""]
        if cat_notes.get(key):
            lines += [f"> {cat_notes[key]}", ""]
        for it in group:
            where = ", ".join(it.jurisdictions)
            lines.append(f"- **{IMPACT_LABEL[it.impact]}** · **[{it.title}]({it.link})** — "
                         f"{it.publisher}, {it.published:%d %b}{' · ' + where if where else ''}  ")
            if it.summary:
                lines.append(f"  {it.summary}  ")
            for pt in it.key_points:
                lines.append(f"  - {pt}")
            if it.why_it_matters:
                lines.append(f"  _Why it matters:_ {it.why_it_matters}  ")
        lines.append("")
    return "\n".join(lines)


# ---------- the web page ----------

# Feed boilerplate ("The post X appeared first on Y") and sentences in which the AI comments on
# its own input ("The description is empty, so ..."). Removed from the page; the second kind
# becomes a small "Limited detail at source" marker instead.
_BOILERPLATE = re.compile(r"\s+The post [^\s].*$", re.S)
# A sentence is a remark about the input when it mentions the item/description/headline it was
# given, or says something "cannot be confirmed". Matched one sentence at a time.
_THIN = re.compile(
    r"\b(?:the|this) (?:item|input|description|feed|feed text|available (?:information|text)|"
    r"provided (?:material|information|text))\b|\bonly (?:a|the|its) headline\b|\bcannot be confirmed\b|"
    r"\bno (?:further )?(?:details?|description) (?:is|are|was|were) (?:given|provided)\b|"
    r"\b(?:full detail|details?)\b[^.]* not in the description\b|\bdescription (?:is|was) (?:empty|truncated)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9'\"‘“])")


def clean_summary(text: str) -> tuple[str, bool]:
    """Return the summary without boilerplate, and whether the source gave little detail."""
    text, boiler = _BOILERPLATE.subn("", text or "")
    parts = [x for x in _SENTENCE.split(text.strip()) if x]
    kept = [x for x in parts if not _THIN.search(x)]
    n = len(parts) - len(kept)
    cleaned = " ".join(kept).strip()
    if cleaned and cleaned[-1] not in ".!?…":
        cleaned += "." if boiler else "…"
    return cleaned, bool(n)


def _page_item(it: dict, week: str) -> dict | None:
    """Slim a stored item down to what the page needs. Older files without categories are skipped."""
    if not it.get("category") or not str(it.get("link", "")).startswith("http"):
        return None
    summary, thin = clean_summary(it.get("summary", ""))
    return {
        "week": week, "title": it.get("title", ""), "link": it["link"],
        "publisher": it.get("publisher", ""), "date": it.get("published", "")[:10],
        "category": it["category"], "impact": it.get("impact", "low"),
        "places": it.get("jurisdictions", []), "summary": summary, "thin": thin,
        "why": it.get("why_it_matters", ""), "points": [p for p in it.get("key_points", []) if p][:5], "ai": it.get("summarised_by", "rules") != "rules",
    }


def collect_site_data(data_dir: Path, labels: dict[str, str], glossary: list[dict] | None = None) -> dict:
    """Merge every weekly JSON file into one dataset for the page.

    `glossary` defaults to config/glossary.yaml of the project that holds `data_dir` (docs/data)."""
    from .glossary import load as load_glossary, terms_in
    if glossary is None:
        glossary = load_glossary(data_dir.parent.parent)
    weeks, items = {}, []
    for f in sorted(data_dir.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("Skipping unreadable %s: %s", f.name, exc)
            continue
        wk = d.get("week") or f.stem
        weeks[wk] = {"note": d.get("editor_note", ""), "cat_notes": d.get("category_notes", {}) or {},
                     "method": d.get("method", "rules"), "generated": d.get("generated", ""),
                     "excluded": len(d.get("excluded", []))}
        items += [p for p in (_page_item(i, wk) for i in d.get("items", [])) if p]
    for i in items:
        i["terms"] = terms_in(" ".join([i["title"], i["summary"], *i["points"], i["why"]]), glossary)
    return {"title": SITE_TITLE,
            "glossary": [{k: g[k] for k in ("term", "plain", "link", "guide")} for g in glossary],
            "categories": [{"key": k, "label": v} for k, v in labels.items()],
            "regions": REGIONS, "weeks": weeks, "items": items}


CSS = """
/* VOICE  calm, exact, like a policy bulletin from a research desk
   IDEA   the printed weekly briefing: masthead, lead paragraph, ruled column of figures, sections
   PICTURE the lead note set large beside the week's figures; stories under ruled section heads
   COLOUR white paper, near-black ink, one deep teal; muted category marks; brick red only for High impact
   TYPE   Libre Caslon Text for headings and the lead, Inter for everything else
   LAYOUT masthead > lead + figures > section links > one full-width band per category */
:root{color-scheme:light dark;
--bg:light-dark(#ffffff,#0d1416);--paper:light-dark(#f6f7f6,#121b1e);--ink:light-dark(#14161a,#e7ecec);
--muted:light-dark(#5c636b,#9aa6a9);--line:light-dark(#dfe2e4,#263236);--accent:light-dark(#0b5d63,#5fb8bd);
--high:light-dark(#a93a2b,#f0846f);--med:light-dark(#8a6212,#e2b75a);--low:light-dark(#6b7278,#8c989b);
--c0:light-dark(#0b5d63,#5fb8bd);--c1:light-dark(#2f5d8a,#79a6d6);--c2:light-dark(#6b4c7a,#b293c2);
--c3:light-dark(#9a6a1c,#d7a552);--c4:light-dark(#9b3d32,#e08a7d);--c5:light-dark(#4b6b2a,#9cc06a)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:clip}
.wrap{max-width:1240px;margin:0 auto;padding:0 max(4vw,16px)}
.serif{font-family:"Libre Caslon Text",Georgia,"Times New Roman",serif}
a{color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}

/* site title, then tabs: Weekly Radar | Carbon Concepts 101 | Emissions game */
.site{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px 20px;padding-top:18px}
.brand{display:inline-flex;align-items:center;gap:10px;text-decoration:none;font-family:"Libre Caslon Text",Georgia,serif;font-size:24px;line-height:1.1;color:var(--ink)}
.brand svg{width:30px;height:30px;flex:none}
.brand .mk-c{fill:var(--accent)}.brand .mk-l{stroke:var(--bg);stroke-width:3;stroke-linecap:round;fill:none}
.tagline{font-size:13px;color:var(--muted)}
.tabs{display:flex;flex-wrap:wrap;gap:4px 26px;padding-top:6px;border-bottom:1px solid var(--line);font-size:14px;font-weight:600}
.tabs a{text-decoration:none;color:var(--muted);padding:8px 0 9px;min-height:40px;display:inline-flex;align-items:center;border-bottom:2px solid transparent;margin-bottom:-1px}
.tabs a:hover{color:var(--ink)}
.tabs a[aria-current=page]{color:var(--ink);border-bottom-color:var(--accent)}
@media (max-width:480px){.tabs{gap:4px 16px;font-size:13px}}

/* masthead */
.mast{padding:36px 0 18px;border-bottom:3px double var(--ink);display:flex;flex-wrap:wrap;gap:18px 32px;align-items:flex-end;justify-content:space-between}
.kicker{font-size:14px;font-weight:600;color:var(--accent);margin:0 0 6px}
h1{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:clamp(34px,4.6vw,50px);line-height:1.05;margin:0;letter-spacing:-.01em;text-wrap:balance}
.meta{color:var(--muted);font-size:13px;margin-top:10px}
.controls{display:flex;flex-wrap:wrap;gap:10px}
.controls label{display:flex;flex-direction:column;gap:4px;font-size:13px;font-weight:500;color:var(--muted)}
.controls select{font:inherit;font-size:15px;color:var(--ink);background-color:var(--bg);border:1px solid var(--line);border-radius:6px;
min-height:44px;padding:8px 34px 8px 12px;min-width:140px;appearance:none;cursor:pointer;
background-image:linear-gradient(45deg,transparent 50%,var(--muted) 50%),linear-gradient(135deg,var(--muted) 50%,transparent 50%);
background-position:calc(100% - 17px) 52%,calc(100% - 12px) 52%;background-size:5px 5px;background-repeat:no-repeat}
.controls select:hover{border-color:var(--muted)}

/* lead + figures */
.lead{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:40px;padding:28px 0 26px;border-bottom:1px solid var(--line)}
.lead h2{font-size:14px;font-weight:600;color:var(--muted);margin:0 0 8px}
#note{font-family:"Libre Caslon Text",Georgia,serif;font-size:19px;line-height:1.6;margin:0;max-width:68ch}
.figs{list-style:none;margin:0;padding:0;border-left:1px solid var(--line);padding-left:24px;align-self:start}
.figs li{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px;color:var(--muted)}
.figs li:last-child{border-bottom:0}
.figs b{font-size:22px;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.figs .hi b{color:var(--high)}

/* section links */
.jump{display:flex;gap:6px 22px;overflow-x:auto;padding:14px 0;border-bottom:1px solid var(--line);font-size:14px;white-space:nowrap}
.jump a{flex:none;text-decoration:none;color:var(--muted);display:inline-flex;align-items:center;gap:7px;min-height:32px}
.jump a:hover{color:var(--ink)}.jump a i{width:9px;height:9px;border-radius:50%;display:inline-block}
.jump a span{font-variant-numeric:tabular-nums;color:var(--ink);font-weight:600}

/* category sections */
.cat{padding:34px 0 10px;border-bottom:1px solid var(--line)}
.cat-h{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.cat-h h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:28px;line-height:1.15;margin:0}
.cat-h .dot{width:12px;height:12px;border-radius:50%;align-self:center;flex:none}
.cat-h .count{font-size:14px;color:var(--muted)}
.cat-note{margin:8px 0 0;font-size:15px;color:var(--muted);max-width:80ch}
.list{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:0 32px;margin-top:14px}
.item{padding:18px 0 20px;border-top:1px solid var(--line)}
.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:8px;font-size:12px}
.imp{font-weight:600;padding:2px 8px;border-radius:4px;line-height:1.5}
.imp.high{background:var(--high);color:var(--bg)}
.imp.medium{color:var(--med);box-shadow:inset 0 0 0 1px currentColor}
.imp.low{color:var(--low);padding-inline:0}
.place{color:var(--muted);background:var(--paper);padding:2px 7px;border-radius:4px}
.item h3{margin:0;font-size:17px;line-height:1.35;font-weight:600;text-wrap:pretty}
.item h3 a{text-decoration:none}.item h3 a:hover{text-decoration:underline;text-underline-offset:3px}
.src{font-size:13px;color:var(--muted);margin-top:4px}
.sum{margin:10px 0 0;font-size:15px;line-height:1.55}
.thin{display:inline-block;margin-left:6px;font-size:12px;color:var(--muted);border-bottom:1px dotted var(--muted)}
.why{margin:8px 0 0;font-size:14px;color:var(--muted);line-height:1.5}
.why b{color:var(--ink);font-weight:600}
.item.fyi h3{font-size:16px;font-weight:500}
.item.fyi .sum{font-size:14px;color:var(--muted)}
.more{font:inherit;font-size:14px;font-weight:600;color:var(--accent);background:none;border:1px solid var(--line);border-radius:6px;min-height:44px;padding:8px 16px;margin:6px 0 20px;cursor:pointer}
.more:hover{border-color:var(--accent)}
.empty{color:var(--muted);font-size:15px;padding:18px 0;border-top:1px solid var(--line);margin-top:14px}
.key{grid-column:1/-1;border-top:1px solid var(--line);padding-top:12px;font-size:14px}
.key summary{cursor:pointer;font-weight:600;color:var(--accent);min-height:32px;display:inline-flex;align-items:center}
.key dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:10px 18px;margin:12px 0 4px;max-width:90ch}
.key dt{padding-top:1px}.key dd{margin:0;color:var(--ink)}.key dd span{color:var(--muted)}
.key p{margin:10px 0 0;color:var(--muted);max-width:90ch}
footer{padding:28px 0 60px;font-size:13px;color:var(--muted);max-width:90ch}
footer p{margin:0 0 6px}

@media (max-width:860px){.lead{grid-template-columns:1fr;gap:20px}
.figs{border-left:0;padding-left:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;border-top:1px solid var(--line);padding-top:12px}
.figs li{flex-direction:column-reverse;align-items:flex-start;gap:0;border:0;padding:0}
.key dl{grid-template-columns:1fr;gap:4px}.key dd{margin-bottom:8px}}
@media (max-width:600px){.mast{padding-top:24px}.controls{width:100%}.controls label{flex:1 1 140px}.controls select{width:100%;min-width:0}
#note{font-size:17px}.figs{grid-template-columns:repeat(2,minmax(0,1fr))}.cat-h h2{font-size:24px}.list{grid-template-columns:1fr}}
@media (prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}
"""

# "Export summary": a button that opens the browser's print dialog, where visitors choose
# "Save as PDF". The print stylesheet below turns the current view (with its filters) into a
# clean briefing: an "At a glance" page (key developments, coverage, how to read the ratings),
# then every story by category, with light colours, no controls and a link to each source.
PRINT_CSS = """
.export-btn{font:inherit;font-size:14px;font-weight:600;color:var(--accent);background:var(--bg);border:1px solid var(--line);border-radius:6px;
min-height:44px;padding:8px 14px;display:inline-flex;align-items:center;gap:8px;cursor:pointer;align-self:flex-end}
.export-btn:hover{border-color:var(--accent)}.export-btn svg{width:16px;height:16px;flex:none}
.print-only{display:none}
.pts{margin:8px 0 0;font-size:14px}
.pts summary{cursor:pointer;color:var(--accent);font-weight:600;min-height:32px;display:inline-flex;align-items:center}
.pts ul{margin:4px 0 0;padding-left:18px;line-height:1.5}.pts li{margin:2px 0}
.terms{margin:4px 0 0;font-size:14px}
.terms summary{cursor:pointer;color:var(--accent);font-weight:600;min-height:32px;display:inline-flex;align-items:center}
.terms dl{margin:4px 0 0;padding:10px 12px;background:var(--paper);border-radius:6px}
.terms dt{font-weight:600}
.guide-link{display:inline-block;margin-top:2px;color:var(--accent);font-weight:600;text-underline-offset:3px;white-space:nowrap}
.terms dd{margin:0 0 8px;color:var(--ink);line-height:1.5}.terms dd:last-child{margin-bottom:0}
@media print{
@page{size:A4;margin:16mm 15mm 18mm}
:root,:root[data-theme]{color-scheme:light !important}
html,body{background:#fff;color:#14161a;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-size:10.5pt;line-height:1.45}
.wrap{max-width:none;padding:0}
.tabs,.controls,.export-btn,.jump,.key,.more,noscript,.thin{display:none !important}
.print-only{display:block}
.site{padding-top:0}.brand{font-size:15pt}.brand svg{width:22px;height:22px}
.mast{padding:14pt 0 10pt;display:block}
h1{font-size:28pt}
.p-filters{margin-top:6pt;font-size:9.5pt;color:#14161a}
.p-filters b{font-weight:600}
.lead{display:block;padding:12pt 0 10pt}
#note{font-size:12pt;max-width:none}
.figs{display:flex;flex-wrap:wrap;gap:4pt 18pt;border:0;border-top:1px solid var(--line);padding:6pt 0 0;margin-top:10pt}
.figs li{border:0;padding:0;gap:5pt;font-size:9pt}.figs b{font-size:12pt}
.cat{padding:16pt 0 4pt;break-before:auto}
.cat-h{break-after:avoid}.cat-h h2{font-size:17pt}
.cat-note{font-size:10pt;break-after:avoid}
.list{display:block;margin-top:6pt}
.item{padding:9pt 0 10pt;break-inside:avoid}
.item h3,.item.fyi h3{font-size:11.5pt}
.item h3 a{text-decoration:none}
.sum,.item.fyi .sum{font-size:10pt;color:#14161a;margin-top:5pt}
.why{font-size:9.5pt;margin-top:4pt}
.p-url{display:block;margin-top:4pt;font-size:9pt;font-weight:600;color:var(--accent);text-decoration:underline;text-underline-offset:2px}
.cat:has(.empty){display:none}
.glance{display:block;padding:14pt 0 6pt;border-bottom:1px solid var(--line)}
.glance h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:17pt;margin:0 0 6pt}
.glance h3{font-size:10pt;font-weight:600;color:var(--muted);margin:12pt 0 4pt;break-after:avoid}
.g-list{list-style:none;margin:0;padding:0}
.g-list li{display:grid;grid-template-columns:62pt minmax(0,1fr);gap:8pt;padding:5pt 0;border-top:1px solid var(--line);break-inside:avoid;font-size:10pt}
.g-list li .imp{justify-self:start;align-self:start;font-size:8pt}
.g-list b{font-weight:600}.g-list a{text-decoration:none}.g-list p{margin:2pt 0 0;color:var(--muted);font-size:9.5pt}
.g-cov{display:grid;grid-template-columns:1fr 1fr;gap:4pt 24pt;font-size:10pt}
.g-cov p{margin:0}.g-cov span{color:var(--muted)}
.g-key{display:grid;grid-template-columns:62pt minmax(0,1fr);gap:4pt 8pt;margin:0;font-size:9.5pt}
.g-key dt .imp{font-size:8pt;display:inline-block}.g-key dd{margin:0;color:var(--muted)}
.p-none{font-size:10pt;color:var(--muted);font-style:italic;margin:5pt 0 0}
.pts summary{display:none}.pts ul{margin:4pt 0 0;font-size:9.5pt}
.terms{display:none !important}
.p-gloss{padding:16pt 0 0;break-before:page}
.p-gloss h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:17pt;margin:0 0 8pt}
.p-gloss dl{display:grid;grid-template-columns:120pt minmax(0,1fr);gap:5pt 12pt;margin:0;font-size:10pt}
.p-gloss dt{font-weight:600;break-inside:avoid}.p-gloss dd{margin:0;break-inside:avoid}
.p-gloss .guide-link{font-size:9pt;white-space:normal}.p-gloss .p-none a{color:var(--accent)}
footer{padding:14pt 0 0;font-size:8.5pt;max-width:none}
footer p:nth-child(2){display:none}
}
"""

JS = r"""
{
const D = JSON.parse(document.getElementById('radar-data').textContent);
const $ = s => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const IMPACT = {high: 'High impact', medium: 'Watch', low: 'FYI'};
const RANK = {high: 0, medium: 1, low: 2};
const SHOW = 6;
const MEANS = {high: 'A binding rule, law or policy was adopted, changed, delayed or struck down',
  medium: 'A consultation, draft, proposal, guidance or major report that may become binding',
  low: 'Background: commentary, analysis, events or company news'};
const opened = new Set();
const GLOSS = D.glossary || [];
let printing = false;
const weeks = Object.keys(D.weeks).sort().reverse();
const yearOf = w => w.slice(0, 4);
const years = [...new Set(weeks.map(yearOf))];
const isoMonday = w => { const y = +w.slice(0, 4), n = +w.slice(6);
  const jan4 = new Date(Date.UTC(y, 0, 4)), day = jan4.getUTCDay() || 7;
  return new Date(jan4.getTime() + ((n - 1) * 7 - (day - 1)) * 864e5); };
const short = d => d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const fmtWeek = w => { const m = isoMonday(w), s = new Date(m.getTime() + 6 * 864e5);
  return `Week ${+w.slice(6)} · ${short(m)} – ${short(s)}`; };
const fmtDate = d => d ? short(new Date(d + 'T00:00:00Z')) : '';

function opt(sel, value, text) { const o = el('option', null, text); o.value = value; sel.append(o); }
function fillWeeks() {
  const y = $('#year').value, s = $('#week'), keep = s.value; s.innerHTML = '';
  opt(s, 'all', 'All weeks');
  weeks.filter(w => y === 'all' || yearOf(w) === y).forEach(w => opt(s, w, (y === 'all' ? w.slice(0,4) + ' · ' : '') + fmtWeek(w)));
  s.value = [...s.options].some(o => o.value === keep) ? keep : (s.options[1] ? s.options[1].value : 'all');
}
const REG = D.regions || {};
const tags = [...new Set(D.items.flatMap(i => i.places))];
const regionOf = t => Object.keys(REG).find(r => REG[r].includes(t)) || 'Other';
function fillRegions() {
  const s = $('#region'); s.innerHTML = '';
  opt(s, 'all', 'All regions');
  [...Object.keys(REG), 'Other'].filter(r => tags.some(t => regionOf(t) === r)).forEach(r => opt(s, r, r));
}
function fillCountries() {
  const r = $('#region').value, s = $('#place'), keep = s.value; s.innerHTML = '';
  opt(s, 'all', r === 'all' || r === 'Global' || r === 'Other' ? 'All countries' : `All of ${r}`);
  tags.filter(t => !(t in REG) && (r === 'all' || regionOf(t) === r)).sort()
      .forEach(t => opt(s, t, t === 'EU' ? 'EU (bloc)' : t));
  s.value = [...s.options].some(o => o.value === keep) ? keep : 'all';
  s.disabled = s.options.length < 2;
}
const inPlace = (i, r, p) => p !== 'all' ? i.places.includes(p)
  : r === 'all' || i.places.some(t => regionOf(t) === r);

// A term's definition, with a "Read the guide" link when Carbon Concepts 101 has a guide for it.
function defn(g) {
  const dd = el('dd', null, g.plain);
  if (g.link) { const a = el('a', 'guide-link', `Read the guide: ${g.guide} →`); a.href = g.link; dd.append(' ', a); }
  return dd;
}

function story(i, w) {
  const it = el('article', 'item' + (i.impact === 'low' ? ' fyi' : '')), row = el('div', 'row');
  const tag = el('span', 'imp ' + i.impact, IMPACT[i.impact]); tag.title = MEANS[i.impact]; row.append(tag);
  i.places.forEach(pl => row.append(el('span', 'place', pl)));
  const h = el('h3');
  if (/^https?:\/\//i.test(i.link || '')) { const a = el('a', null, i.title); a.href = i.link; a.target = '_blank'; a.rel = 'noopener'; h.append(a); }
  else h.textContent = i.title;
  const src = [i.publisher, fmtDate(i.date)];
  if (w === 'all') src.push(i.week);
  if (i.ai) src.push('AI summary');
  it.append(row, h, el('div', 'src', src.filter(Boolean).join(' · ')));
  if (i.summary) { const s = el('p', 'sum', i.summary);
    if (i.thin) { const t = el('span', 'thin', 'Limited detail at source'); t.title = 'The feed gave little detail. Check the original article.'; s.append(t); }
    it.append(s); }
  if (!i.summary && !i.why) it.append(el('p', 'p-none print-only', 'Headline only: the source gave no description. Open the original for details.'));
  if (i.points && i.points.length) { const dt = el('details', 'pts'); dt.open = printing;
    dt.append(el('summary', null, `Key details (${i.points.length})`)); const ul = el('ul');
    i.points.forEach(p => ul.append(el('li', null, p))); dt.append(ul); it.append(dt); }
  if (i.terms && i.terms.length) { const dt = el('details', 'terms');
    dt.append(el('summary', null, `Terms explained (${i.terms.length})`)); const dl = el('dl');
    i.terms.forEach(n => { const g = GLOSS[n]; dl.append(el('dt', null, g.term), defn(g)); });
    dt.append(dl); it.append(dt); }
  if (i.why) { const q = el('p', 'why'); q.append(el('b', null, 'Why it matters: '), i.why); it.append(q); }
  if (i.link) { let host = ''; try { host = new URL(i.link).hostname.replace(/^www\./, ''); } catch (e) {}
    const u = el('a', 'p-url print-only', 'Read the original' + (host ? ` at ${host}` : '') + ' ↗'); u.href = i.link; it.append(u); }
  return it;
}

// The "At a glance" page that opens the exported summary (print only).
function glance(items, w) {
  const g = $('#glance'); g.innerHTML = '';
  g.append(el('h2', null, 'At a glance'));
  const key = items.filter(i => i.impact !== 'low')
    .sort((a, b) => RANK[a.impact] - RANK[b.impact] || b.date.localeCompare(a.date));
  g.append(el('h3', null, key.length ? `Key developments: ${key.length} rated High impact or Watch` : 'Key developments'));
  if (!key.length) g.append(el('p', 'p-none', 'No stories rated High impact or Watch in this view.'));
  const ul = el('ul', 'g-list');
  key.forEach(i => { const li = el('li'), body = el('div'), a = el('a');
    a.href = i.link; a.append(el('b', null, i.title)); body.append(a);
    const take = i.why || i.summary; if (take) body.append(el('p', null, take));
    li.append(el('span', 'imp ' + i.impact, IMPACT[i.impact]), body); ul.append(li); });
  g.append(ul);
  const low = items.length - key.length;
  if (low) g.append(el('p', 'p-none', `Plus ${low} FYI ${low === 1 ? 'story' : 'stories'} for background, listed by topic below.`));
  g.append(el('h3', null, 'Coverage'));
  const cov = el('div', 'g-cov'), count = (arr) => { const m = {}; arr.forEach(k => m[k] = (m[k] || 0) + 1);
    return Object.entries(m).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} (${n})`).join(', '); };
  const by = (label, text) => { const p = el('p'); p.append(el('span', null, label + ': '), text || 'none'); cov.append(p); };
  by('By topic', count(items.map(i => (D.categories.find(c => c.key === i.category) || {label: i.category}).label)));
  by('By region', count(items.flatMap(i => [...new Set(i.places.map(regionOf))])));
  by('Countries and blocs', count(items.flatMap(i => i.places.filter(t => !(t in REG)))));
  by('Sources', count(items.map(i => i.publisher)));
  g.append(cov);
  g.append(el('h3', null, 'How to read the ratings'));
  const dl = el('dl', 'g-key');
  ['high', 'medium', 'low'].forEach(k => { const dt = el('dt'); dt.append(el('span', 'imp ' + k, IMPACT[k])); dl.append(dt, el('dd', null, MEANS[k] + '.')); });
  g.append(dl);
}

function render() {
  const y = $('#year').value, w = $('#week').value, r = $('#region').value, p = $('#place').value, im = $('#impact').value;
  const items = D.items.filter(i => (y === 'all' || yearOf(i.week) === y) && (w === 'all' || i.week === w)
                                && inPlace(i, r, p) && (im === 'all' || i.impact === im));
  const one = w !== 'all' ? D.weeks[w] : null;
  const filtered = r !== 'all' || p !== 'all' || im !== 'all';
  const where = p !== 'all' ? p : r !== 'all' ? r : '';

  $('#note-h').textContent = one && !filtered ? `This week · ${fmtWeek(w)}` : 'This view';
  $('#note').textContent = one && one.note && !filtered ? one.note
    : `${items.length} update${items.length === 1 ? '' : 's'}` + (im !== 'all' ? ` rated ${IMPACT[im]}` : '') + (where ? ` tagged ${where}` : '')
      + (w === 'all' ? ` across ${new Set(items.map(i => i.week)).size} week(s)` + (y !== 'all' ? ` of ${y}` : '') : ` in ${fmtWeek(w)}`) + '.';
  $('#n-items').textContent = items.length;
  $('#n-high').textContent = items.filter(i => i.impact === 'high').length;
  $('#n-watch').textContent = items.filter(i => i.impact === 'medium').length;
  $('#n-places').textContent = new Set(items.flatMap(i => i.places)).size;
  $('#n-pubs').textContent = new Set(items.map(i => i.publisher)).size;
  const m = one ? one.method : null;
  $('#meta').textContent = (one ? `Published ${fmtDate(one.generated.slice(0, 10))} · ` : '')
    + (m === 'llm' ? 'Summaries written by Claude' : m === 'llm_failed' ? 'AI summaries unavailable this run, showing feed text'
       : m === 'rules' ? 'Summaries from feed text' : 'Archive view')
    + ' · Approved publishers only' + (one && one.excluded ? ` · ${one.excluded} marketing or opinion items screened out` : '');

  const sel = id => $(id).selectedOptions[0].textContent;
  $('#p-filters').innerHTML = '';
  [['Week', w === 'all' ? (y === 'all' ? 'All weeks' : `All weeks of ${y}`) : `${w.slice(0, 4)} · ${fmtWeek(w)}`],
   ['Region', sel('#region')], ['Country', sel('#place')], ['Impact', sel('#impact')]]
    .forEach(([k, v], n) => $('#p-filters').append(n ? ' · ' : '', el('b', null, k + ': '), v));
  glance(items, w);
  const jump = $('#jump'), main = $('#cats'); jump.innerHTML = ''; main.innerHTML = '';
  D.categories.forEach((c, idx) => {
    const list = items.filter(i => i.category === c.key)
      .sort((a, b) => RANK[a.impact] - RANK[b.impact] || b.date.localeCompare(a.date));
    const colour = `var(--c${idx % 6})`, id = 'cat-' + c.key.replace(/[^a-z0-9]/gi, '-');
    const ja = el('a'); ja.href = '#' + id; const dot = el('i'); dot.style.background = colour;
    ja.append(dot, c.label + ' ', el('span', null, list.length)); jump.append(ja);
    ja.addEventListener('click', e => { e.preventDefault(); document.getElementById(id).scrollIntoView(); });

    const sec = el('section', 'cat'); sec.id = id;
    const h = el('div', 'cat-h'), d = el('span', 'dot'); d.style.background = colour;
    h.append(d, el('h2', null, c.label), el('span', 'count', list.length === 1 ? '1 story' : `${list.length} stories`));
    sec.append(h);
    const cn = one && !filtered && one.cat_notes[c.key];
    if (cn) sec.append(el('p', 'cat-note', cn));
    if (!list.length) { sec.append(el('div', 'empty', 'No stories for this selection.')); main.append(sec); return; }
    const body = el('div', 'list'), all = printing || opened.has(c.key);
    (all ? list : list.slice(0, SHOW)).forEach(i => body.append(story(i, w)));
    sec.append(body);
    if (!all && list.length > SHOW) {
      const b = el('button', 'more', `Show ${list.length - SHOW} more in ${c.label}`); b.type = 'button';
      b.addEventListener('click', () => { opened.add(c.key); render(); });
      sec.append(b);
    }
    main.append(sec);
  });
  const used = [...new Set(items.flatMap(i => i.terms || []))].sort((a, b) => a - b);
  if (used.length) { const sec = el('section', 'p-gloss print-only'); sec.append(el('h2', null, 'Terms used in this briefing'));
    const dl = el('dl'); used.forEach(n => dl.append(el('dt', null, GLOSS[n].term), defn(GLOSS[n])));
    const more = el('p', 'p-none'), a = el('a', null, 'Carbon Concepts 101'); a.href = 'explainers.html';
    more.append('More plain-language guides, with diagrams: ', a, ' on the website.'); sec.append(dl, more); main.append(sec); }
  try { history.replaceState(null, '', '#' + new URLSearchParams({year: y, week: w, region: r, country: p, impact: im}).toString()); } catch (e) {}
}

const s = new URLSearchParams(location.hash.slice(1));
opt($('#year'), 'all', 'All years'); years.forEach(y => opt($('#year'), y, y));
$('#year').value = years.includes(s.get('year')) || s.get('year') === 'all' ? s.get('year') : (years[0] || 'all');
fillWeeks(); if (s.get('week') && [...$('#week').options].some(o => o.value === s.get('week'))) $('#week').value = s.get('week');
fillRegions();
const sc = s.get('country'), sr = s.get('region') || (sc && sc !== 'all' && tags.includes(sc) ? (sc in REG ? sc : regionOf(sc)) : 'all');
if ([...$('#region').options].some(o => o.value === sr)) $('#region').value = sr;
fillCountries(); if (sc && [...$('#place').options].some(o => o.value === sc)) $('#place').value = sc;
if (['high', 'medium', 'low'].includes(s.get('impact'))) $('#impact').value = s.get('impact');
const pageTitle = document.title;
addEventListener('beforeprint', () => { printing = true; render(); const w = $('#week').value;
  document.title = `${D.title} - Weekly Radar` + (w === 'all' ? '' : ` ${w}`); });
addEventListener('afterprint', () => { printing = false; render(); document.title = pageTitle; });
$('#export').addEventListener('click', () => print());
$('#year').addEventListener('change', () => { fillWeeks(); render(); });
$('#region').addEventListener('change', () => { fillCountries(); opened.clear(); render(); });
['#week', '#place', '#impact'].forEach(q => $(q).addEventListener('change', () => { opened.clear(); render(); }));
render();
}
"""


TABS = [("index.html", BRIEFING_TITLE), ("explainers.html", "Carbon Concepts 101"), ("scope-game.html", "Emissions game")]


MARK = ('<svg viewBox="0 0 30 30" aria-hidden="true" focusable="false"><circle cx="15" cy="15" r="15" class="mk-c"/>'
        '<path d="M8 10h14M8 15h9M8 20h12" class="mk-l"/></svg>')


PDF_ICON = ('<svg viewBox="0 0 16 16" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.6" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M2.5 13.5h11"/></svg>')


def site_tabs(active: str) -> str:
    """The tab row at the top of every page; `active` is the page's file name."""
    links = "".join(f'<a href="{href}"' + (' aria-current="page"' if href == active else "") + f">{label}</a>"
                    for href, label in TABS)
    brand = (f'<div class="site"><a class="brand" href="index.html">{MARK}<span>{escape(SITE_TITLE)}</span></a>'
             f'<span class="tagline">{escape(SITE_TAGLINE)}</span></div>')
    return f'{brand}<nav class="tabs" aria-label="Site">{links}</nav>'


def to_html(site: dict) -> str:
    data = json.dumps(site, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(BRIEFING_TITLE)} · {escape(SITE_TITLE)}</title>
<meta name="description" content="Weekly AI-summarised briefing on emissions accounting, decarbonisation and climate policy from reputable sources.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Libre+Caslon+Text&display=swap">
<style>{CSS}{PRINT_CSS}</style></head><body><div class="wrap">
{site_tabs("index.html")}
<header class="mast"><div><p class="kicker">Weekly briefing on climate regulation and decarbonisation</p>
<h1>{escape(BRIEFING_TITLE)}</h1><div class="meta" id="meta"></div>
<p class="p-filters print-only" id="p-filters"></p></div>
<div class="controls">
<label>Year<select id="year"></select></label>
<label>Week<select id="week"></select></label>
<label>Region<select id="region"></select></label>
<label>Country<select id="place"></select></label>
<label>Impact<select id="impact"><option value="all">All ratings</option><option value="high">High impact</option>
<option value="medium">Watch</option><option value="low">FYI</option></select></label>
<button type="button" class="export-btn" id="export" title="Save this week's briefing as a PDF: choose Save as PDF in the print dialog. It follows the filters you have set.">{PDF_ICON}Export summary</button>
</div></header>
<section class="lead" aria-labelledby="note-h">
<div><h2 id="note-h">This week</h2><p id="note"></p></div>
<ul class="figs" aria-label="Figures for this view">
<li><span>Updates</span><b id="n-items">0</b></li>
<li class="hi"><span>High impact</span><b id="n-high">0</b></li>
<li><span>Watch</span><b id="n-watch">0</b></li>
<li><span>Countries and regions</span><b id="n-places">0</b></li>
<li><span>Publishers</span><b id="n-pubs">0</b></li>
</ul>
<details class="key"><summary>What the impact ratings mean</summary>
<dl>
<dt><span class="imp high">High impact</span></dt><dd>A binding rule, law or policy was adopted, changed, delayed or struck down: a final rule, a law passed,
a court ruling, a deadline moved. <span>It is likely to change what companies must do, or by when.</span></dd>
<dt><span class="imp medium">Watch</span></dt><dd>Something that may become binding or shape practice: a consultation, exposure draft, proposal,
official guidance or a significant report. <span>Worth tracking, and sometimes responding to before a comment deadline.</span></dd>
<dt><span class="imp low">FYI</span></dt><dd>Background: commentary, analysis, events and company news.
<span>Useful context, with no direct change to obligations.</span></dd>
</dl>
<p>How a rating is set: words in the headline give a first rating (for example "adopted" or "court ruling" for High impact,
"consultation" or "draft" for Watch). When AI summaries are on, Claude then checks each story against the definitions above
and may move it up or down. Ratings are a guide for triage, not legal advice.</p>
</details></section>
<section class="glance print-only" id="glance" aria-hidden="true"></section>
<nav class="jump" id="jump" aria-label="Categories"></nav>
<main id="cats"></main>
<noscript><p>This page needs JavaScript. Weekly digests are also available as Markdown in the repository's <code>digests/</code> folder.</p></noscript>
<footer><p>How it works: stories are gathered from specialist climate outlets and approved publishers, screened for marketing and opinion,
sorted into categories, de-duplicated and summarised by Claude. Every headline links to the original publisher.</p>
<p>New to a term? <a href="explainers.html">Carbon Concepts 101</a> explains the core ideas in plain language, with diagrams.</p>
<p>Not legal advice. Always check the primary source before acting on it.</p></footer>
</div><script type="application/json" id="radar-data">{data}</script><script>{JS}</script></body></html>"""


def merge_week(path: Path, new: dict) -> dict:
    """A second run in the same week adds to that week's file instead of replacing it."""
    if not path.exists():
        return new
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return new
    if not new["items"]:  # nothing new: keep the earlier digest as it was
        old["excluded"] = _merge_by_link(old.get("excluded", []), new["excluded"])
        return old
    ids = {i.get("id") for i in new["items"]}
    merged = dict(new)
    merged["items"] = new["items"] + [i for i in old.get("items", []) if i.get("id") not in ids]
    merged["category_notes"] = {**(old.get("category_notes") or {}), **new["category_notes"]}
    merged["excluded"] = _merge_by_link(old.get("excluded", []), new["excluded"])
    if old.get("method") == "llm" and new["method"] != "llm":
        merged["method"], merged["editor_note"] = "llm", old.get("editor_note", new["editor_note"])
    return merged


def _merge_by_link(a: list[dict], b: list[dict]) -> list[dict]:
    seen, out = set(), []
    for e in b + a:
        if e.get("link") not in seen:
            seen.add(e.get("link"))
            out.append(e)
    return out


def write_outputs(root: Path, week: str, note: str, cat_notes: dict[str, str], items: list[Item],
                  labels: dict[str, str], method: str, generated: datetime,
                  excluded: list[Item] | None = None) -> dict[str, Path]:
    digests, docs = root / "digests", root / "docs"
    data = docs / "data"
    for d in (digests, data):
        d.mkdir(parents=True, exist_ok=True)

    md = digests / f"{week}.md"
    md.write_text(to_markdown(week, note, cat_notes, items, labels), encoding="utf-8")

    js = data / f"{week}.json"
    record = {
        "week": week, "generated": generated.isoformat(), "method": method,
        "editor_note": note, "category_notes": cat_notes, "categories": labels,
        "items": [i.to_dict() for i in items],
        # kept for transparency: what was screened out, and why
        "excluded": [{"title": i.title, "publisher": i.publisher, "link": i.link, "reason": i.excluded}
                     for i in (excluded or [])],
    }
    js.write_text(json.dumps(merge_week(js, record), indent=2, ensure_ascii=False), encoding="utf-8")

    index = docs / "index.html"
    index.write_text(to_html(collect_site_data(data, labels)), encoding="utf-8")
    from .explainers import write_explainers  # imported here: these pages reuse this module's styles
    from .game import write_game
    paths = {"markdown": md, "json": js, "index": index, "explainers": write_explainers(root)}
    game = write_game(root)
    if game:
        paths["game"] = game
    return paths
