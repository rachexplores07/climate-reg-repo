"""Build the Carbon Concepts 101 page (docs/explainers.html) from the files in content/explainers/.

Each explainer is one Markdown file with a short YAML header:

    ---
    title: Carbon tax
    short: A fixed price on each tonne of emissions, set by government.
    group: Carbon pricing          # optional label shown above the title
    order: 20                      # optional; lower numbers come first
    facts:                         # optional "at a glance" rows
      - [Price set by, Government]
    related: [ets, cbam]           # optional; file names of other explainers
    sources:                       # optional further reading
      - [EU ETS overview, https://...]
    figure: One-line caption for the diagram   # optional
    ---
    Plain-language body. Paragraphs, "## " subheadings, "- " and "1. " lists,
    **bold**, *italic* and [links](https://...) are supported.

A diagram is picked up from content/explainers/diagrams/<file name>.svg when one exists. It is
inlined into the page, so it can use the page's colours through classes (see DIAGRAM_CSS) and
follows light and dark mode. The strip of steps at the top of the page comes from _overview.yaml.

Run on its own (no feeds fetched) to rebuild the explainers page and the briefing page's tabs:

    PYTHONPATH=src python -m radar.explainers
"""
from __future__ import annotations

import datetime as dt
import logging
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

import yaml

from .render import CSS, SITE_TITLE, site_tabs

log = logging.getLogger(__name__)

PAGE_TITLE = "Carbon Concepts 101"


@dataclass
class Explainer:
    slug: str
    title: str
    short: str = ""
    group: str = ""
    order: int = 100
    facts: list[tuple[str, str]] = field(default_factory=list)
    related: list[str] = field(default_factory=list)
    sources: list[tuple[str, str]] = field(default_factory=list)
    body: str = ""
    figure: str = ""
    diagram: str = ""
    updated: dt.date | None = None


# ---------- reading ----------

def _pairs(value) -> list[tuple[str, str]]:
    """Accept [label, value] lists or {label: value} maps."""
    out = []
    for row in value or []:
        if isinstance(row, dict):
            out += [(str(k), str(v)) for k, v in row.items()]
        elif isinstance(row, (list, tuple)) and len(row) == 2 and not any(isinstance(x, dict) for x in row):
            out.append((str(row[0]), str(row[1])))
        else:
            log.warning("Skipping row %r: write it as [label, value] and put quotes around text with a colon", row)
    return out


def parse(path: Path) -> Explainer | None:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError as exc:
            log.warning("Skipping %s: the header is not valid YAML (%s)", path.name, exc)
            return None
        body = m.group(2)
    title = str(meta.get("title") or "").strip()
    if not title:
        log.warning("Skipping %s: it has no title", path.name)
        return None
    return Explainer(slug=path.stem, title=title, short=str(meta.get("short") or "").strip(),
                     group=str(meta.get("group") or "").strip(), order=int(meta.get("order", 100)),
                     facts=_pairs(meta.get("facts")), related=[str(r) for r in meta.get("related") or []],
                     sources=_pairs(meta.get("sources")), body=body.strip(),
                     figure=str(meta.get("figure") or "").strip(), diagram=_diagram(path.parent, path.stem),
                     updated=as_date(meta.get("updated"), path.name))


def as_date(value, where: str = "") -> dt.date | None:
    """A YAML date (2026-12-05), or None with a warning if it can't be read."""
    if not value:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        log.warning("%s: updated date %r is not YYYY-MM-DD", where, value)
        return None


def fmt_date(d: dt.date) -> str:
    """5 December 2026"""
    return f"{d.day} {d:%B %Y}"


def _diagram(folder: Path, slug: str) -> str:
    """The explainer's SVG diagram, ready to inline, or "" if there is none."""
    f = folder / "diagrams" / f"{slug}.svg"
    if not f.is_file():
        return ""
    svg = f.read_text(encoding="utf-8")
    svg = re.sub(r"<\?xml.*?\?>|<!DOCTYPE.*?>", "", svg, flags=re.S)
    svg = re.sub(r"<script\b.*?</script>|\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", svg, flags=re.S | re.I)
    m = re.search(r"<svg\b", svg)
    return svg[m.start():].strip() if m else ""


def load_overview(folder: Path) -> dict:
    f = folder / "_overview.yaml"
    if not f.is_file():
        return {}
    try:
        return yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        log.warning("Skipping _overview.yaml: %s", exc)
        return {}


def load(folder: Path) -> list[Explainer]:
    found = [e for e in (parse(f) for f in sorted(folder.glob("*.md")) if not f.name.startswith("_")) if e]
    return sorted(found, key=lambda e: (e.order, e.title.lower()))


# ---------- a small Markdown subset ----------

def _safe_url(url: str) -> str:
    url = url.strip()
    return url if re.match(r"(https?://|#|[\w./-]+\.html)", url) else "#"


def inline(text: str) -> str:
    """Escape, then apply **bold**, *italic* and [text](url)."""
    s = escape(text, quote=False)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{escape(_safe_url(m.group(2)))}"'
                         + (' target="_blank" rel="noopener"' if m.group(2).startswith("http") else "")
                         + f">{m.group(1)}</a>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def to_html_blocks(md: str) -> str:
    out = []
    for block in re.split(r"\n\s*\n", md.strip()):
        lines = [ln.rstrip() for ln in block.strip().split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].startswith("## "):
            out.append(f"<h3>{inline(lines[0][3:].strip())}</h3>")
            lines = lines[1:]
            if not lines:
                continue
        if all(re.match(r"\s*[-*] ", ln) for ln in lines):
            items = (inline(re.sub(r"^\s*[-*] ", "", ln)) for ln in lines)
            out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
        elif all(re.match(r"\s*\d+[.)] ", ln) for ln in lines):
            items = (inline(re.sub(r"^\s*\d+[.)] ", "", ln)) for ln in lines)
            out.append("<ol>" + "".join(f"<li>{i}</li>" for i in items) + "</ol>")
        else:
            out.append(f"<p>{inline(' '.join(ln.strip() for ln in lines))}</p>")
    return "\n".join(out)


# ---------- the page ----------

EXTRA_CSS = """
.ex-lead{grid-template-columns:minmax(0,1fr);padding-bottom:4px;border-bottom:0}
.ex-lead p{margin:0 0 14px}
.ex{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:12px 40px;padding:38px 0 30px;border-bottom:1px solid var(--line)}
.ex-head{grid-column:1/-1}
.ex .group{font-size:13px;font-weight:600;color:var(--accent);margin:0 0 6px}
.ex h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:30px;line-height:1.15;margin:0}
.ex .short{font-family:"Libre Caslon Text",Georgia,serif;font-size:19px;line-height:1.55;margin:12px 0 0;max-width:62ch}
.ex-body{max-width:68ch;font-size:16px}
.ex-body p{margin:0 0 14px}
.ex-body h3{font-size:16px;font-weight:600;margin:22px 0 8px}
.ex-body ul,.ex-body ol{margin:0 0 14px;padding-left:20px}.ex-body li{margin:0 0 6px}
.ex-body a,.ex-side a{color:var(--accent);text-underline-offset:3px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.ex-side{grid-column:2;grid-row:2/span 2;align-self:start;border-left:1px solid var(--line);padding-left:24px;font-size:14px}
.ex-side h3{font-size:13px;font-weight:600;color:var(--muted);margin:0 0 6px}
.ex-side dl{margin:0 0 20px}
.ex-side dt{color:var(--muted);font-size:13px;padding-top:8px;border-top:1px solid var(--line)}
.ex-side dt:first-child{border-top:0;padding-top:0}
.ex-side dd{margin:2px 0 8px;color:var(--ink)}
.ex-side ul{list-style:none;margin:0 0 20px;padding:0}.ex-side li{margin:0 0 6px}
.ex-fig{grid-column:1;margin:4px 0 8px;padding:22px 22px 14px;background:var(--paper);border-radius:8px;max-width:720px}
.ex-fig figcaption{font-size:13px;color:var(--muted);margin-top:10px}
.dg{display:block;width:100%;height:auto;overflow:visible}
.dg text{font-family:Inter,system-ui,sans-serif;font-size:17px;fill:var(--ink)}
.dg .sm{font-size:14.5px}.dg .b{font-weight:600}.dg .m{fill:var(--muted)}.dg .mid{text-anchor:middle}.dg .end{text-anchor:end}
.dg .w{fill:var(--bg)}.dg .c1t{fill:var(--c1)}.dg .c3t{fill:var(--c3)}.dg .hit{fill:var(--high)}.dg .act{fill:var(--accent)}
.dg .f-high{fill:var(--high)}.dg .f-acc{fill:var(--accent)}.dg .f-soft{fill:var(--bg)}.dg .f-ink{fill:var(--ink)}.dg .f-c1{fill:var(--c1)}.dg .f-c3{fill:var(--c3)}.dg .f-c5{fill:var(--c5)}
.dg .op{opacity:.45}
.dg [class*=s-]{stroke-width:1.5}.dg .thick{stroke-width:3}.dg .dash{stroke-dasharray:7 6}
.dg .s-ink{stroke:var(--ink)}.dg path.s-ink{fill:none}.dg .s-acc{stroke:var(--accent)}.dg .s-high{stroke:var(--high)}.dg .s-white{stroke:var(--bg)}
.dg .s-c1{stroke:var(--c1)}.dg .s-c3{stroke:var(--c3)}.dg .s-c5{stroke:var(--c5);stroke-linejoin:round}
.ex-fig + .ex-body{grid-column:1}
/* the big picture: four steps joined by a rule */
.big{padding:30px 0 34px;border-bottom:1px solid var(--line)}
.big h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:28px;margin:0}
.big>p{margin:6px 0 0;color:var(--muted);font-size:15px}
.steps{list-style:none;margin:22px 0 0;padding:0;display:grid;grid-template-columns:repeat(var(--n,4),minmax(0,1fr));gap:24px;position:relative}
.steps:before{content:"";position:absolute;left:44px;right:calc(100% / var(--n,4) - 62px);top:44px;border-top:2px dashed var(--line)}
.big + .ex{border-top:0}
.parts a{color:var(--accent);font-weight:600;text-underline-offset:3px}
.step{position:relative}
.step .ic{width:88px;height:88px;border-radius:50%;background:var(--paper);display:grid;place-items:center;position:relative;box-shadow:0 0 0 6px var(--bg)}
.step .ic svg{width:52px;height:52px}
.step .n{position:absolute;top:-2px;right:-4px;width:28px;height:28px;border-radius:50%;background:var(--accent);color:var(--bg);font-size:14px;font-weight:600;display:grid;place-items:center}
.step h3{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:21px;line-height:1.2;margin:16px 0 4px}
.step .q{font-weight:600;font-size:15px;margin:0 0 6px}
.step .a{font-size:14.5px;color:var(--muted);margin:0 0 10px}
.step ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.step li a{display:inline-flex;align-items:center;min-height:32px;padding:4px 10px;border-radius:6px;background:var(--paper);color:var(--accent);font-size:14px;font-weight:600;text-decoration:none}
.step li a:hover{background:var(--line)}
.ico{fill:none;stroke:var(--accent);stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.play{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px 32px;margin:26px 0 4px;padding:22px 26px;background:var(--paper);border-radius:10px;border-left:4px solid var(--accent)}
.play>div{max-width:68ch}.play .group{font-size:13px;font-weight:600;color:var(--accent);margin:0 0 4px}
.play h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:24px;margin:0 0 6px}.play p{margin:0;font-size:15px}
.play-go{display:inline-flex;align-items:center;min-height:44px;padding:9px 20px;border-radius:6px;background:var(--accent);color:var(--bg);font-weight:600;text-decoration:none;white-space:nowrap}
.play-go:hover{filter:brightness(1.1)}
.ex .upd{margin:10px 0 0;font-size:13px;color:var(--muted)}
.top{display:inline-block;margin-top:6px;font-size:13px;color:var(--muted)}
@media (max-width:860px){.steps{grid-template-columns:repeat(2,minmax(0,1fr));row-gap:30px}.steps:before{display:none}
.ex-lead,.ex{grid-template-columns:1fr}
.ex-side,.ex-fig,.ex-fig + .ex-body{grid-column:auto;grid-row:auto}
.ex-side{border-left:0;padding-left:0;border-top:1px solid var(--line);padding-top:14px}}
@media (max-width:600px){.ex h2{font-size:25px}.ex .short{font-size:17px}
.steps{grid-template-columns:1fr;gap:0}
.step{display:grid;grid-template-columns:64px minmax(0,1fr);column-gap:16px;padding:0 0 22px}
.step:not(:last-child):after{content:"";position:absolute;left:31px;top:68px;bottom:4px;border-left:2px dashed var(--line)}
.step .ic{width:64px;height:64px;grid-row:span 5}.step .ic svg{width:38px;height:38px}
.step .n{width:24px;height:24px;font-size:12px;right:-6px}.step h3{margin-top:2px}
.ex-fig{margin-inline:-12px;padding:16px 10px 12px;overflow-x:auto;overscroll-behavior-x:contain}
.ex-fig .dg{min-width:540px}.ex-fig figcaption:after{content:" Swipe sideways to see all of it."}}
"""


def _with_class(svg: str) -> str:
    return svg.replace("<svg", '<svg class="dg" focusable="false"', 1)


ICONS = {  # 52x52 line icons for the big-picture steps
    "measure": '<path d="M8 44h36M14 44V28M24 44V18M34 44V10"/><path d="M10 22l10-8 8 5 14-11"/>',
    "price": '<path d="M26 6H44V24L24 44 8 28Z"/><circle cx="36" cy="14" r="3"/><path d="M18 30l8-8M20 24h6v6"/>',
    "border": '<path d="M26 4v44" stroke-dasharray="4 4"/><rect x="6" y="18" width="14" height="14" rx="2"/>'
              '<path d="M22 25h20M36 19l6 6-6 6"/>',
    "credit": '<rect x="6" y="14" width="40" height="26" rx="4"/><path d="M15 27l5 5 10-10"/><path d="M36 22v10"/>',
    "report": '<path d="M12 4h20l8 8v36H12z"/><path d="M32 4v8h8"/><path d="M18 38V30M25 38V24M32 38V18"/>',
    "target": '<circle cx="26" cy="26" r="20"/><circle cx="26" cy="26" r="12"/><circle cx="26" cy="26" r="4"/><path d="M26 26L44 8M38 8h6v6"/>',
    "science": '<path d="M20 4h12M22 4v16L10 42a4 4 0 0 0 4 6h24a4 4 0 0 0 4-6L30 20V4"/><path d="M15 34h22"/>',
    "talks": '<circle cx="26" cy="26" r="20"/><path d="M6 26h40M26 6c-7 7-7 33 0 40M26 6c7 7 7 33 0 40"/>',
    "deal": '<path d="M14 4h24v44H14z"/><path d="M20 14h12M20 22h12M20 30h6"/><path d="M24 40l4 3 6-8"/>',
    "money": '<ellipse cx="22" cy="14" rx="14" ry="6"/><path d="M8 14v10c0 3.3 6.3 6 14 6s14-2.7 14-6V14"/><path d="M8 24v10c0 3.3 6.3 6 14 6"/><path d="M34 30l8 8 8-8M42 38V22" transform="translate(-4 4)"/>',
    "goals": '<circle cx="26" cy="26" r="20"/><path d="M26 6v8M26 38v8M6 26h8M38 26h8M12 12l6 6M34 34l6 6M40 12l-6 6M18 34l-6 6"/><circle cx="26" cy="26" r="6"/>',
}


def overview_html(ov: dict, titles: dict[str, str], sid: str = "big") -> str:
    steps = ov.get("steps") or []
    if not steps:
        return ""
    cards = []
    for n, st in enumerate(steps, 1):
        links = "".join(f'<li><a href="#{escape(r)}">{escape(titles[r])}</a></li>'
                        for r in st.get("links") or [] if r in titles)
        icon = ICONS.get(str(st.get("icon")), ICONS["measure"])
        cards.append(f'<li class="step"><div class="ic"><svg viewBox="0 0 52 52" class="ico" aria-hidden="true">{icon}</svg>'
                     f'<span class="n" aria-hidden="true">{n}</span></div>'
                     f'<h3><span class="sr">Step {n}: </span>{escape(str(st.get("title", "")))}</h3>'
                     f'<p class="q">{escape(str(st.get("question", "")))}</p>'
                     f'<p class="a">{inline(str(st.get("answer", "")))}</p>'
                     + (f"<ul>{links}</ul>" if links else "") + "</li>")
    return (f'<section class="big" id="{escape(sid)}" aria-labelledby="{escape(sid)}-h">'
            f'<h2 id="{escape(sid)}-h">{escape(str(ov.get("title") or "The big picture"))}</h2>'
            + (f'<p>{inline(str(ov["intro"]))}</p>' if ov.get("intro") else "")
            + f'<ol class="steps" style="--n:{len(steps)}">{"".join(cards)}</ol></section>')


def strips(overview: dict) -> list[dict]:
    """The overview strips: a `strips:` list, or the older single strip with top-level `steps:`."""
    if overview.get("strips"):
        return [s for s in overview["strips"] if isinstance(s, dict)]
    return [overview] if overview.get("steps") else []


def sections(explainers: list[Explainer], overview: dict) -> list[tuple[dict | None, list[Explainer]]]:
    """Pair each strip with the guides it links to first; guides no strip links to come last."""
    placed, out = set(), []
    for st in strips(overview):
        linked = {r for step in st.get("steps") or [] for r in step.get("links") or []}
        group = [e for e in explainers if e.slug in linked and e.slug not in placed]
        placed |= {e.slug for e in group}
        out.append((st, group))
    rest = [e for e in explainers if e.slug not in placed]
    if rest:
        out.append((None, rest))
    return out


def _article(e: Explainer, titles: dict[str, str]) -> str:
    side = []
    if e.facts:
        side.append("<h3>At a glance</h3><dl>" + "".join(
            f"<dt>{inline(k)}</dt><dd>{inline(v)}</dd>" for k, v in e.facts) + "</dl>")
    rel = [r for r in e.related if r in titles and r != e.slug]
    for r in e.related:
        if r not in titles:
            log.warning("%s.md: related explainer %r not found", e.slug, r)
    if rel:
        side.append("<h3>Related</h3><ul>" + "".join(
            f'<li><a href="#{escape(r)}">{escape(titles[r])}</a></li>' for r in rel) + "</ul>")
    if e.sources:
        side.append("<h3>Further reading</h3><ul>" + "".join(
            f'<li><a href="{escape(_safe_url(u))}" target="_blank" rel="noopener">{escape(t)}</a></li>'
            for t, u in e.sources) + "</ul>")
    head = (f'<div class="ex-head">' + (f'<p class="group">{escape(e.group)}</p>' if e.group else "")
            + f"<h2>{escape(e.title)}</h2>" + (f'<p class="short">{inline(e.short)}</p>' if e.short else "")
            + (f'<p class="upd">Updated <time datetime="{e.updated.isoformat()}">{fmt_date(e.updated)}</time></p>' if e.updated else "")
            + "</div>")
    return (f'<article class="ex" id="{escape(e.slug)}" aria-labelledby="{escape(e.slug)}-h">'
            + head.replace("<h2>", f'<h2 id="{escape(e.slug)}-h">', 1)
            + (f'<figure class="ex-fig">{_with_class(e.diagram)}'
               + (f"<figcaption>{inline(e.figure)}</figcaption>" if e.figure else "") + "</figure>" if e.diagram else "")
            + f'<div class="ex-body">{to_html_blocks(e.body)}<a class="top" href="#top">Back to the list</a></div>'
            + (f'<aside class="ex-side">{"".join(side)}</aside>' if side else "") + "</article>")


PLAY = """<aside class="play" aria-labelledby="play-h"><div><p class="group">Try it yourself</p>
<h2 id="play-h">Grounds for Change: the emissions accounting game</h2>
<p>Play the new Head of Sustainability at a coffee company: sort its activities into scopes, work out its footprint,
then spend a budget to cut it. About 10 minutes, with illustrative numbers.</p></div>
<a class="play-go" href="scope-game.html">Play the game</a></aside>"""


def page_html(explainers: list[Explainer], overview: dict | None = None) -> str:
    titles = {e.slug: e.title for e in explainers}
    parts, nav = [], []
    for i, (st, group) in enumerate(sections(explainers, overview or {})):
        if st is not None:
            sid = str(st.get("id") or ("big" if i == 0 else f"part-{i + 1}"))
            parts.append(overview_html(st, titles, sid))
            nav.append(f'<a href="#{escape(sid)}">{escape(str(st.get("title") or "The big picture"))}</a>')
        parts += [_article(e, titles) for e in group]
        if i == 0:
            parts.append(PLAY)
    body = "\n".join(parts) if explainers else \
        '<p class="empty">No explainers yet. Add a Markdown file to content/explainers/.</p>'
    n = len(explainers)
    dates = [e.updated for e in explainers if e.updated]
    last = (f' · Last updated <time datetime="{max(dates).isoformat()}">{fmt_date(max(dates))}</time>') if dates else ""
    parts_line = (f'<p class="meta parts">{len(nav)} parts: ' + " · ".join(nav) + "</p>") if len(nav) > 1 else ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(PAGE_TITLE)} · {escape(SITE_TITLE)}</title>
<meta name="description" content="Plain-language guides, with diagrams and official sources, to the carbon ideas behind the weekly briefing: from Scope 1, 2 and 3, net zero and carbon pricing to COPs, the Paris Agreement and the SDGs.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Libre+Caslon+Text&display=swap">
<style>{CSS}{EXTRA_CSS}</style></head><body><div class="wrap" id="top">
{site_tabs("explainers.html")}
<header class="mast"><div><p class="kicker">Plain-language guides</p>
<h1>{escape(PAGE_TITLE)}</h1><div class="meta">{n} guide{'' if n == 1 else 's'}{last} · Plain language, no prior knowledge needed</div></div></header>
<section class="lead ex-lead" aria-label="About these guides">
<div><p id="note">The weekly briefing uses terms like ETS, CBAM, Scope 3 and COP a lot. These short guides explain what each one means,
how it works and why it matters, so the news makes sense without a policy background.</p>
<p class="meta">Each guide starts with a one-line answer and a diagram, then the detail. Links at the side point to the official sources.</p>
{parts_line}</div>
</section>
<main>{body}</main>
<footer><p>These explainers are a simplified introduction. Rules, prices and dates change, so check the official sources linked with each one.</p>
<p>Not legal advice. Always check the primary source before acting on it.</p></footer>
</div></body></html>"""


def write_explainers(root: Path) -> Path:
    """Render content/explainers/*.md into docs/explainers.html and return its path."""
    folder = root / "content" / "explainers"
    found = load(folder) if folder.is_dir() else []
    out = root / "docs" / "explainers.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page_html(found, load_overview(folder) if folder.is_dir() else {}), encoding="utf-8")
    return out


def main() -> int:
    """Rebuild the explainers page, and the briefing page from the weekly data already saved."""
    from .classify import Classifier
    from .render import collect_site_data, to_html

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    root = Path(__file__).resolve().parents[2]
    out = write_explainers(root)
    log.info("wrote %s", out.relative_to(root))
    from .game import write_game
    game = write_game(root)
    if game:
        log.info("wrote %s", game.relative_to(root))
    topics = yaml.safe_load((root / "config/topics.yaml").read_text(encoding="utf-8"))
    labels = Classifier(topics).labels
    data = root / "docs" / "data"
    if data.is_dir():
        index = root / "docs" / "index.html"
        index.write_text(to_html(collect_site_data(data, labels)), encoding="utf-8")
        log.info("wrote %s", index.relative_to(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
