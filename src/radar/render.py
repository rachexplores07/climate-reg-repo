"""Write the digest as Markdown, JSON and a static HTML site (for GitHub Pages)."""
from __future__ import annotations

import json
from datetime import datetime
from html import escape
from pathlib import Path

from .models import Item

IMPACT_LABEL = {"high": "High impact", "medium": "Watch", "low": "FYI"}


def week_id(d: datetime) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


# ---------- Markdown ----------

def to_markdown(week: str, note: str, items: list[Item], labels: dict[str, str]) -> str:
    lines = [f"# Climate Reg Radar — {week}", "", f"_{note}_", ""]
    for impact in ("high", "medium", "low"):
        group = [i for i in items if i.impact == impact]
        if not group:
            continue
        lines += [f"## {IMPACT_LABEL[impact]}", ""]
        for it in group:
            tags = ", ".join(labels[t] for t in it.topics)
            lines.append(f"- **[{it.title}]({it.link})** — {it.publisher}, {it.published:%d %b}  ")
            if it.summary:
                lines.append(f"  {it.summary}  ")
            if it.why_it_matters:
                lines.append(f"  _Why it matters:_ {it.why_it_matters}  ")
            lines.append(f"  `{tags}`")
        lines.append("")
    return "\n".join(lines)


# ---------- HTML ----------

CSS = """
:root{--bg:#f7f6f2;--card:#fff;--ink:#1d2a24;--muted:#5d6b64;--line:#e3e1d9;
--accent:#1f6b4f;--high:#b4441f;--med:#a07a12;--low:#5d6b64}
@media (prefers-color-scheme:dark){:root{--bg:#121714;--card:#1a211d;--ink:#e6ebe8;
--muted:#9aa8a1;--line:#2b342f;--accent:#5fbf96;--high:#ef8a63;--med:#e0bb55;--low:#9aa8a1}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:40px 20px 80px}
header .kicker{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--accent);font-weight:600}
h1{font-size:34px;line-height:1.15;margin:6px 0 4px}h2{font-size:15px;text-transform:uppercase;
letter-spacing:.06em;color:var(--muted);margin:36px 0 12px;border-bottom:1px solid var(--line);padding-bottom:6px}
.note{font-size:18px;margin:18px 0 8px;padding:16px 18px;background:var(--card);border-left:4px solid var(--accent);border-radius:6px}
.meta{color:var(--muted);font-size:14px}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0 4px}
.filters button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;
padding:5px 12px;font-size:13px;cursor:pointer}.filters button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.item{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:10px 0}
.item a.t{color:var(--ink);font-weight:600;font-size:17px;text-decoration:none}.item a.t:hover{text-decoration:underline}
.item p{margin:6px 0}.why{font-size:15px}.why b{color:var(--accent)}
.tags{margin-top:8px;display:flex;flex-wrap:wrap;gap:6px}.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--bg);color:var(--muted)}
.imp{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.05em}
.imp.high{color:var(--high)}.imp.medium{color:var(--med)}.imp.low{color:var(--low)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.stat .n{font-size:26px;font-weight:700}.stat .l{font-size:13px;color:var(--muted)}
.archive a{color:var(--accent)}footer{margin-top:50px;font-size:13px;color:var(--muted)}
"""

JS = """
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 const t=b.dataset.topic;document.querySelectorAll('.item').forEach(el=>{
  el.style.display=(t==='all'||el.dataset.topics.split(' ').includes(t))?'':'none'});
 document.querySelectorAll('section.grp').forEach(s=>{
  s.style.display=[...s.querySelectorAll('.item')].some(i=>i.style.display!=='none')?'':'none'})}));
"""


def _item_html(it: Item, labels: dict[str, str]) -> str:
    tags = "".join(f'<span class="tag">{escape(labels[t])}</span>' for t in it.topics)
    tags += "".join(f'<span class="tag">{escape(j)}</span>' for j in it.jurisdictions)
    summary = f"<p>{escape(it.summary)}</p>" if it.summary else ""
    why = f'<p class="why"><b>Why it matters:</b> {escape(it.why_it_matters)}</p>' if it.why_it_matters else ""
    return f"""<article class="item" data-topics="{' '.join(it.topics)}">
<span class="imp {it.impact}">{IMPACT_LABEL[it.impact]}</span>
<div><a class="t" href="{escape(it.link)}" target="_blank" rel="noopener">{escape(it.title)}</a></div>
<div class="meta">{escape(it.publisher)} · {it.published:%d %b %Y}</div>
{summary}{why}<div class="tags">{tags}</div></article>"""


def to_html(week: str, note: str, items: list[Item], labels: dict[str, str],
            method: str, archive: list[str], generated: datetime, is_index: bool) -> str:
    prefix = "weeks/" if is_index else ""
    present = [k for k in labels if any(k in i.topics for i in items)]
    filters = '<button class="on" data-topic="all">All</button>' + "".join(
        f'<button data-topic="{k}">{escape(labels[k])}</button>' for k in present)
    groups = ""
    for impact in ("high", "medium", "low"):
        g = [i for i in items if i.impact == impact]
        if g:
            groups += f'<section class="grp"><h2>{IMPACT_LABEL[impact]} · {len(g)}</h2>' + \
                      "".join(_item_html(i, labels) for i in g) + "</section>"
    if not groups:
        groups = '<p class="meta">Nothing passed the relevance filter this week.</p>'
    n_high = sum(i.impact == "high" for i in items)
    juris = sorted({j for i in items for j in i.jurisdictions})
    arch = " · ".join(f'<a href="{prefix}{w}.html">{w}</a>' for w in archive[:26])
    how = "summaries by Claude" if method == "llm" else "summaries from feed text (no LLM key set)"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Climate Reg Radar — {week}</title><style>{CSS}</style></head><body><div class="wrap">
<header><div class="kicker">Climate Reg Radar · weekly</div><h1>Sustainability reporting &amp; GHG regulation — {week}</h1>
<div class="meta">Generated {generated:%d %b %Y %H:%M} UTC · {how}</div></header>
<div class="note">{escape(note)}</div>
<div class="stats"><div class="stat"><div class="n">{len(items)}</div><div class="l">relevant updates</div></div>
<div class="stat"><div class="n">{n_high}</div><div class="l">high impact</div></div>
<div class="stat"><div class="n">{len(juris)}</div><div class="l">jurisdictions: {escape(', '.join(juris) or '–')}</div></div></div>
<div class="filters">{filters}</div>{groups}
<h2>Archive</h2><p class="archive">{arch or '–'}</p>
<footer>Automated monitor: RSS ingestion → keyword taxonomy scoring → de-duplication → LLM summarisation.
Headlines link to original publishers. Not legal advice.</footer>
</div><script>{JS}</script></body></html>"""


def write_outputs(root: Path, week: str, note: str, items: list[Item],
                  labels: dict[str, str], method: str, generated: datetime) -> dict[str, Path]:
    digests, docs = root / "digests", root / "docs"
    weeks, data = docs / "weeks", docs / "data"
    for d in (digests, weeks, data):
        d.mkdir(parents=True, exist_ok=True)

    md = digests / f"{week}.md"
    md.write_text(to_markdown(week, note, items, labels), encoding="utf-8")

    js = data / f"{week}.json"
    js.write_text(json.dumps({"week": week, "generated": generated.isoformat(), "method": method,
                              "editor_note": note, "items": [i.to_dict() for i in items]},
                             indent=2, ensure_ascii=False), encoding="utf-8")

    archive = sorted({p.stem for p in weeks.glob("*.html")} | {week}, reverse=True)
    page = weeks / f"{week}.html"
    page.write_text(to_html(week, note, items, labels, method, archive, generated, False), encoding="utf-8")
    index = docs / "index.html"
    index.write_text(to_html(week, note, items, labels, method, archive, generated, True), encoding="utf-8")
    return {"markdown": md, "json": js, "week_page": page, "index": index}
