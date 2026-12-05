"""Write the digest as Markdown + JSON per week, and one interactive web page (GitHub Pages).

The web page holds every week's stories, so visitors can filter by year, week and country.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from html import escape
from pathlib import Path

from .classify import rank
from .models import Item

log = logging.getLogger(__name__)

SITE_TITLE = "Climate Regulations Radar"
IMPACT_LABEL = {"high": "High impact", "medium": "Watch", "low": "FYI"}


def week_id(d: datetime) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def by_category(items: list[Item], labels: dict[str, str]) -> list[tuple[str, list[Item]]]:
    """Categories in the order of topics.yaml, items within each ranked by impact."""
    return [(k, rank([i for i in items if i.category == k])) for k in labels
            if any(i.category == k for i in items)]


# ---------- Markdown ----------

def to_markdown(week: str, note: str, cat_notes: dict[str, str], items: list[Item], labels: dict[str, str]) -> str:
    lines = [f"# {SITE_TITLE} — {week}", "", f"_{note}_", ""]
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
            if it.why_it_matters:
                lines.append(f"  _Why it matters:_ {it.why_it_matters}  ")
        lines.append("")
    return "\n".join(lines)


# ---------- the web page ----------

def _page_item(it: dict, week: str) -> dict | None:
    """Slim a stored item down to what the page needs. Older files without categories are skipped."""
    if not it.get("category") or not str(it.get("link", "")).startswith("http"):
        return None
    return {
        "week": week, "title": it.get("title", ""), "link": it["link"],
        "publisher": it.get("publisher", ""), "date": it.get("published", "")[:10],
        "category": it["category"], "impact": it.get("impact", "low"),
        "places": it.get("jurisdictions", []), "summary": it.get("summary", ""),
        "why": it.get("why_it_matters", ""), "ai": it.get("summarised_by", "rules") != "rules",
    }


def collect_site_data(data_dir: Path, labels: dict[str, str]) -> dict:
    """Merge every weekly JSON file into one dataset for the page."""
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
    return {"title": SITE_TITLE,
            "categories": [{"key": k, "label": v} for k, v in labels.items()],
            "weeks": weeks, "items": items}


CSS = """
:root{--bg:#f2f1ec;--card:#fff;--ink:#16211c;--muted:#5b6862;--line:#dcd9cf;--accent:#1f6b4f;
--high:#b4441f;--med:#9a7410;--low:#6b7872;
--c0:#1f6b4f;--c1:#2f6f9f;--c2:#7a4f9a;--c3:#a5641c;--c4:#9a3b4f;--c5:#4b6b2a}
@media (prefers-color-scheme:dark){:root{--bg:#0f1412;--card:#18201c;--ink:#e6ebe8;--muted:#9aa8a1;
--line:#2a332e;--accent:#5fbf96;--high:#ef8a63;--med:#e0bb55;--low:#9aa8a1;
--c0:#3f9c76;--c1:#4e8fc4;--c2:#9a76bb;--c3:#c98a3f;--c4:#c0607a;--c5:#7b9c4f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1320px;margin:0 auto;padding:36px 24px 80px}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:22px}
.kicker{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);font-weight:700}
h1{font-size:38px;line-height:1.1;margin:6px 0 6px;letter-spacing:-.01em}
.meta{color:var(--muted);font-size:13px}
.controls{display:flex;flex-wrap:wrap;gap:10px}
.controls label{display:flex;flex-direction:column;font-size:11px;font-weight:700;letter-spacing:.06em;
text-transform:uppercase;color:var(--muted);gap:4px}
.controls select{font:inherit;font-size:14px;color:var(--ink);background:var(--card);border:2px solid var(--ink);
border-radius:0;padding:7px 30px 7px 10px;min-width:150px;appearance:none;cursor:pointer;
background-image:linear-gradient(45deg,transparent 50%,var(--ink) 50%),linear-gradient(135deg,var(--ink) 50%,transparent 50%);
background-position:calc(100% - 15px) 52%,calc(100% - 10px) 52%;background-size:5px 5px;background-repeat:no-repeat}
.controls select:focus{outline:3px solid var(--accent);outline-offset:1px}
.top{display:grid;grid-template-columns:2fr 1fr 1fr 1fr 1fr;gap:12px;margin-bottom:12px}
.block{background:var(--card);border:2px solid var(--ink);padding:16px 18px}
.note{font-size:16px;line-height:1.5}
.note .lbl,.stat .l{font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.stat .n{font-size:34px;font-weight:800;line-height:1.1;margin-top:4px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.cat{background:var(--card);border:2px solid var(--ink);display:flex;flex-direction:column;min-height:220px}
.cat-h{color:#fff;padding:12px 16px;display:flex;justify-content:space-between;align-items:baseline}
.cat-h h2{margin:0;font-size:18px;letter-spacing:-.005em}.cat-h .count{font-weight:800;font-size:22px}
.cat-note{padding:10px 16px;font-size:13px;color:var(--muted);border-bottom:2px solid var(--line)}
.list{padding:4px 16px 8px;overflow:auto;max-height:620px}
.empty{padding:16px;color:var(--muted);font-size:14px}.cat.is-empty{min-height:0}
.item{padding:12px 0;border-bottom:1px solid var(--line)}.item:last-child{border-bottom:0}
.item a{color:var(--ink);font-weight:650;text-decoration:none;font-size:15px}.item a:hover{text-decoration:underline}
.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:4px}
.imp{font-size:10px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;padding:2px 6px;border:1.5px solid currentColor}
.imp.high{color:var(--high)}.imp.medium{color:var(--med)}.imp.low{color:var(--low)}
.place{font-size:11px;color:var(--muted);background:var(--bg);padding:1px 6px}
.src{font-size:12px;color:var(--muted);margin-top:2px}
.sum{margin:6px 0 0;font-size:13.5px}.why{margin:4px 0 0;font-size:13px;color:var(--muted)}
.why b{color:var(--ink)}
.ai{font-size:9.5px;font-weight:800;letter-spacing:.06em;color:var(--accent);border:1.5px solid var(--accent);padding:0 4px;margin-right:5px;vertical-align:1px}
footer{margin-top:40px;font-size:12px;color:var(--muted);border-top:2px solid var(--line);padding-top:14px}
@media (max-width:1050px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.top{grid-template-columns:1fr 1fr}.note{grid-column:1/-1}}
@media (max-width:680px){.grid{grid-template-columns:1fr}h1{font-size:30px}.controls select{min-width:0;width:100%}.controls label{flex:1 1 140px}}
"""

JS = r"""
const D = JSON.parse(document.getElementById('radar-data').textContent);
const $ = s => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const IMPACT = {high: 'High impact', medium: 'Watch', low: 'FYI'};
const RANK = {high: 0, medium: 1, low: 2};
const weeks = Object.keys(D.weeks).sort().reverse();
const yearOf = w => w.slice(0, 4);
const years = [...new Set(weeks.map(yearOf))];
const isoMonday = w => { const y = +w.slice(0, 4), n = +w.slice(6);
  const jan4 = new Date(Date.UTC(y, 0, 4)), day = jan4.getUTCDay() || 7;
  return new Date(jan4.getTime() + ((n - 1) * 7 - (day - 1)) * 864e5); };
const short = d => d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const fmtWeek = w => { const m = isoMonday(w), s = new Date(m.getTime() + 6 * 864e5);
  return `Week ${+w.slice(6)} · ${short(m)} – ${short(s)}`; };

function opt(sel, value, text) { const o = el('option', null, text); o.value = value; sel.append(o); }
function fillWeeks() {
  const y = $('#year').value, s = $('#week'), keep = s.value; s.innerHTML = '';
  opt(s, 'all', 'All weeks');
  weeks.filter(w => y === 'all' || yearOf(w) === y).forEach(w => opt(s, w, (y === 'all' ? w.slice(0,4) + ' · ' : '') + fmtWeek(w)));
  s.value = [...s.options].some(o => o.value === keep) ? keep : (s.options[1] ? s.options[1].value : 'all');
}
function fillPlaces() {
  const s = $('#place'), keep = s.value; s.innerHTML = '';
  opt(s, 'all', 'All countries & regions');
  const counts = {}; D.items.forEach(i => i.places.forEach(p => counts[p] = (counts[p] || 0) + 1));
  Object.keys(counts).sort().forEach(p => opt(s, p, p));
  if ([...s.options].some(o => o.value === keep)) s.value = keep;
}

function render() {
  const y = $('#year').value, w = $('#week').value, p = $('#place').value;
  const items = D.items.filter(i => (y === 'all' || yearOf(i.week) === y) && (w === 'all' || i.week === w)
                                && (p === 'all' || i.places.includes(p)));
  const one = w !== 'all' ? D.weeks[w] : null;

  // summary blocks
  $('#note').textContent = one && one.note && p === 'all' ? one.note
    : `${items.length} update${items.length === 1 ? '' : 's'}` + (p !== 'all' ? ` tagged ${p}` : '')
      + (w === 'all' ? ` across ${new Set(items.map(i => i.week)).size} week(s)` + (y !== 'all' ? ` of ${y}` : '') : ` in ${w}`) + '.';
  $('#n-items').textContent = items.length;
  $('#n-high').textContent = items.filter(i => i.impact === 'high').length;
  $('#n-pubs').textContent = new Set(items.map(i => i.publisher)).size;
  $('#n-places').textContent = new Set(items.flatMap(i => i.places)).size;
  const m = one ? one.method : null;
  $('#meta').textContent = (one ? `${w} · generated ${one.generated.slice(0, 10)} · ` : '')
    + (m === 'llm' ? 'AI summaries by Claude' : m === 'llm_failed' ? 'AI summaries unavailable this run · showing feed text'
       : m === 'rules' ? 'summaries from feed text (no AI key set)' : 'archive view')
    + ' · approved publishers only' + (one && one.excluded ? ` · ${one.excluded} marketing/opinion items screened out` : '');

  // category blocks
  const grid = $('#grid'); grid.innerHTML = '';
  D.categories.forEach((c, idx) => {
    const list = items.filter(i => i.category === c.key)
      .sort((a, b) => RANK[a.impact] - RANK[b.impact] || b.date.localeCompare(a.date));
    const card = el('section', 'cat' + (list.length ? '' : ' is-empty'));
    const h = el('div', 'cat-h'); h.style.background = `var(--c${idx % 6})`;
    h.append(el('h2', null, c.label), el('span', 'count', list.length));
    card.append(h);
    const cn = one && p === 'all' && one.cat_notes[c.key];
    if (cn) { const d = el('div', 'cat-note'); d.append(el('span', 'ai', 'AI'), cn); card.append(d); }
    const body = el('div', 'list');
    if (!list.length) body.append(el('div', 'empty', 'No stories for this selection.'));
    list.forEach(i => {
      const a = el('a', null, i.title); a.href = i.link; a.target = '_blank'; a.rel = 'noopener';
      const it = el('article', 'item'), row = el('div', 'row');
      row.append(el('span', 'imp ' + i.impact, IMPACT[i.impact]));
      i.places.forEach(pl => row.append(el('span', 'place', pl)));
      it.append(row, a, el('div', 'src', `${i.publisher} · ${i.date}` + (w === 'all' ? ` · ${i.week}` : '')));
      if (i.summary) { const s = el('p', 'sum'); if (i.ai) s.append(el('span', 'ai', 'AI')); s.append(i.summary); it.append(s); }
      if (i.why) { const q = el('p', 'why'); q.append(el('b', null, 'Why it matters: '), i.why); it.append(q); }
      body.append(it);
    });
    card.append(body); grid.append(card);
  });
  const params = new URLSearchParams({year: y, week: w, country: p});
  history.replaceState(null, '', '#' + params.toString());
}

// set up dropdowns, honouring a shared link like #year=2026&week=2026-W49&country=EU
const s = new URLSearchParams(location.hash.slice(1));
opt($('#year'), 'all', 'All years'); years.forEach(y => opt($('#year'), y, y));
$('#year').value = years.includes(s.get('year')) || s.get('year') === 'all' ? s.get('year') : (years[0] || 'all');
fillWeeks(); if (s.get('week') && [...$('#week').options].some(o => o.value === s.get('week'))) $('#week').value = s.get('week');
fillPlaces(); if (s.get('country')) $('#place').value = s.get('country');
if (!$('#place').value) $('#place').value = 'all';
$('#year').addEventListener('change', () => { fillWeeks(); render(); });
$('#week').addEventListener('change', render);
$('#place').addEventListener('change', render);
render();
"""


def to_html(site: dict) -> str:
    data = json.dumps(site, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(SITE_TITLE)}</title>
<meta name="description" content="Weekly AI-summarised briefing on emissions accounting, decarbonisation and climate policy from reputable sources.">
<style>{CSS}</style></head><body><div class="wrap">
<header><div><div class="kicker">Weekly briefing</div><h1>{escape(SITE_TITLE)}</h1>
<div class="meta" id="meta"></div></div>
<div class="controls">
<label>Year<select id="year" aria-label="Year"></select></label>
<label>Week<select id="week" aria-label="Week"></select></label>
<label>Country / region<select id="place" aria-label="Country or region"></select></label>
</div></header>
<div class="top">
<div class="block note"><div class="lbl">This view</div><div id="note"></div></div>
<div class="block stat"><div class="l">Updates</div><div class="n" id="n-items">0</div></div>
<div class="block stat"><div class="l">High impact</div><div class="n" id="n-high">0</div></div>
<div class="block stat"><div class="l">Countries / regions</div><div class="n" id="n-places">0</div></div>
<div class="block stat"><div class="l">Publishers</div><div class="n" id="n-pubs">0</div></div>
</div>
<main class="grid" id="grid"></main>
<noscript><p>This page needs JavaScript. Weekly digests are also available as Markdown in the repository's <code>digests/</code> folder.</p></noscript>
<footer>Automated pipeline: RSS ingestion → approved-publisher filter → marketing &amp; opinion screen → category scoring →
de-duplication → AI summaries (Claude). Headlines link to the original publishers. Not legal advice.</footer>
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
    return {"markdown": md, "json": js, "index": index}
