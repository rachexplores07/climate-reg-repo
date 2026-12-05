"""Write the digest as Markdown, JSON and a static HTML site (for GitHub Pages)."""
from __future__ import annotations

import json
from datetime import datetime
from html import escape
from pathlib import Path

from .classify import rank
from .models import Item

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
    lines = [f"# Climate Reg Radar — {week}", "", f"_{note}_", ""]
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


# ---------- HTML ----------

CSS = """
:root{--bg:#f7f6f2;--card:#fff;--ink:#1d2a24;--muted:#5d6b64;--line:#e3e1d9;
--accent:#1f6b4f;--soft:#e8f1ec;--high:#b4441f;--med:#a07a12;--low:#5d6b64}
@media (prefers-color-scheme:dark){:root{--bg:#121714;--card:#1a211d;--ink:#e6ebe8;
--muted:#9aa8a1;--line:#2b342f;--accent:#5fbf96;--soft:#1f2c25;--high:#ef8a63;--med:#e0bb55;--low:#9aa8a1}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:880px;margin:0 auto;padding:40px 20px 80px}
header .kicker{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--accent);font-weight:600}
h1{font-size:34px;line-height:1.15;margin:6px 0 4px}
h2{font-size:22px;margin:44px 0 6px;display:flex;align-items:baseline;gap:10px}
h2 .count{font-size:14px;font-weight:500;color:var(--muted)}
h3{font-size:15px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:44px 0 12px;
border-bottom:1px solid var(--line);padding-bottom:6px}
.note{font-size:18px;margin:18px 0 8px;padding:16px 18px;background:var(--card);border-left:4px solid var(--accent);border-radius:6px}
.catnote{color:var(--muted);margin:0 0 12px;font-size:15px}
.meta{color:var(--muted);font-size:14px}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0;align-items:center}
.filters .lbl{font-size:13px;color:var(--muted);width:72px}
.filters button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;
padding:5px 12px;font-size:13px;cursor:pointer}.filters button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.item{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:10px 0}
.item a.t{color:var(--ink);font-weight:600;font-size:17px;text-decoration:none}.item a.t:hover{text-decoration:underline}
.item p{margin:8px 0 4px}.why{font-size:15px}.why b{color:var(--accent)}
.ai{display:inline-block;font-size:11px;font-weight:600;letter-spacing:.04em;color:var(--accent);
background:var(--soft);border-radius:4px;padding:1px 6px;margin-right:6px;vertical-align:1px}
.tags{margin-top:8px;display:flex;flex-wrap:wrap;gap:6px}.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--bg);color:var(--muted)}
.imp{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.05em}
.imp.high{color:var(--high)}.imp.medium{color:var(--med)}.imp.low{color:var(--low)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.stat .n{font-size:26px;font-weight:700}.stat .l{font-size:13px;color:var(--muted)}
.archive a{color:var(--accent)}footer{margin-top:50px;font-size:13px;color:var(--muted)}
"""

JS = """
const sel={cat:'all',jur:'all'};
function apply(){document.querySelectorAll('.item').forEach(el=>{
 const okC=sel.cat==='all'||el.dataset.cat===sel.cat;
 const okJ=sel.jur==='all'||el.dataset.jur.split('|').includes(sel.jur);
 el.style.display=okC&&okJ?'':'none'});
 document.querySelectorAll('section.cat').forEach(s=>{
  s.style.display=[...s.querySelectorAll('.item')].some(i=>i.style.display!=='none')?'':'none'})}
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 const k=b.dataset.k;b.parentElement.querySelectorAll('button').forEach(x=>x.classList.remove('on'));
 b.classList.add('on');sel[k]=b.dataset.v;apply()}));
"""


def _item_html(it: Item) -> str:
    tags = "".join(f'<span class="tag">{escape(j)}</span>' for j in it.jurisdictions)
    ai = '<span class="ai">AI SUMMARY</span>' if it.ai_summary else ""
    summary = f"<p>{ai}{escape(it.summary)}</p>" if it.summary else ""
    why = f'<p class="why"><b>Why it matters:</b> {escape(it.why_it_matters)}</p>' if it.why_it_matters else ""
    name = it.domain.split(".")[0].replace("-", "") if it.domain else ""
    site = f" · {escape(it.domain)}" if name and name not in it.publisher.lower().replace(" ", "") else ""
    return f"""<article class="item" data-cat="{it.category}" data-jur="{escape('|'.join(it.jurisdictions))}">
<span class="imp {it.impact}">{IMPACT_LABEL[it.impact]}</span>
<div><a class="t" href="{escape(it.link)}" target="_blank" rel="noopener">{escape(it.title)}</a></div>
<div class="meta">{escape(it.publisher)}{site} · {it.published:%d %b %Y}</div>
{summary}{why}{'<div class="tags">' + tags + '</div>' if tags else ''}</article>"""


def _filters(key: str, label: str, options: list[tuple[str, str]]) -> str:
    btns = f'<button class="on" data-k="{key}" data-v="all">All</button>' + "".join(
        f'<button data-k="{key}" data-v="{escape(v)}">{escape(t)}</button>' for v, t in options)
    return f'<div class="filters"><span class="lbl">{label}</span>{btns}</div>'


def to_html(week: str, note: str, cat_notes: dict[str, str], items: list[Item], labels: dict[str, str],
            method: str, archive: list[str], generated: datetime, is_index: bool) -> str:
    prefix = "weeks/" if is_index else ""
    groups = by_category(items, labels)
    sections = "".join(
        f'<section class="cat"><h2>{escape(labels[k])}<span class="count">{len(g)}</span></h2>'
        + (f'<p class="catnote"><span class="ai">AI</span>{escape(cat_notes[k])}</p>' if cat_notes.get(k) else "")
        + "".join(_item_html(i) for i in g) + "</section>"
        for k, g in groups) or '<p class="meta">Nothing passed the relevance filter this week.</p>'
    juris = sorted({j for i in items for j in i.jurisdictions})
    n_high = sum(i.impact == "high" for i in items)
    n_pubs = len({i.publisher for i in items})
    filters = _filters("cat", "Category", [(k, labels[k]) for k, _ in groups])
    if juris:
        filters += _filters("jur", "Region", [(j, j) for j in juris])
    arch = " · ".join(f'<a href="{prefix}{w}.html">{w}</a>' for w in archive[:26])
    how = "AI summaries by Claude" if method == "llm" else "summaries from feed text (no AI key set)"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Climate Reg Radar — {week}</title><style>{CSS}</style></head><body><div class="wrap">
<header><div class="kicker">Climate Reg Radar · weekly</div><h1>Emissions, decarbonisation &amp; climate policy — {week}</h1>
<div class="meta">Generated {generated:%d %b %Y %H:%M} UTC · {how} · approved publishers only</div></header>
<div class="note">{escape(note)}</div>
<div class="stats"><div class="stat"><div class="n">{len(items)}</div><div class="l">relevant updates</div></div>
<div class="stat"><div class="n">{n_high}</div><div class="l">high impact</div></div>
<div class="stat"><div class="n">{len(groups)}</div><div class="l">categories</div></div>
<div class="stat"><div class="n">{n_pubs}</div><div class="l">publishers</div></div></div>
{filters}{sections}
<h3>Archive</h3><p class="archive">{arch or '–'}</p>
<footer>Automated monitor: RSS ingestion → approved-publisher filter → category scoring → de-duplication →
AI summarisation. Headlines link to the original publishers. Not legal advice.</footer>
</div><script>{JS}</script></body></html>"""


def write_outputs(root: Path, week: str, note: str, cat_notes: dict[str, str], items: list[Item],
                  labels: dict[str, str], method: str, generated: datetime) -> dict[str, Path]:
    digests, docs = root / "digests", root / "docs"
    weeks, data = docs / "weeks", docs / "data"
    for d in (digests, weeks, data):
        d.mkdir(parents=True, exist_ok=True)

    md = digests / f"{week}.md"
    md.write_text(to_markdown(week, note, cat_notes, items, labels), encoding="utf-8")

    js = data / f"{week}.json"
    js.write_text(json.dumps({"week": week, "generated": generated.isoformat(), "method": method,
                              "editor_note": note, "category_notes": cat_notes,
                              "categories": labels, "items": [i.to_dict() for i in items]},
                             indent=2, ensure_ascii=False), encoding="utf-8")

    archive = sorted({p.stem for p in weeks.glob("*.html")} | {week}, reverse=True)
    page = weeks / f"{week}.html"
    page.write_text(to_html(week, note, cat_notes, items, labels, method, archive, generated, False), encoding="utf-8")
    index = docs / "index.html"
    index.write_text(to_html(week, note, cat_notes, items, labels, method, archive, generated, True), encoding="utf-8")
    return {"markdown": md, "json": js, "week_page": page, "index": index}
