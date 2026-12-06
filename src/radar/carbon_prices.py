"""Carbon prices tab: carbon tax and ETS prices from the World Bank Carbon Pricing Dashboard.

This is kept apart from the news pipeline. It reads one data file, data/carbon_prices.json,
and writes one page, docs/carbon-prices.html.

    python -m radar.carbon_prices                  build the page from the saved data
    python -m radar.carbon_prices --refresh        first try to download the latest World Bank data
    python -m radar.carbon_prices --from-html FILE first import the dashboard's price page saved from a browser

How fresh the data can be: the World Bank updates the dashboard once a year in full (in May, with its
State and Trends of Carbon Pricing report) and at irregular times in between. Each price is a snapshot
as of 1 April of that year, not a daily market price. The dashboard sits behind bot protection, so
--refresh may be turned away. When that happens the saved data is kept and the log says so; this
module never tries to get around the protection. --from-html is the manual fallback.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import statistics
import urllib.error
import urllib.request
from html import escape
from pathlib import Path

from .render import CSS, SITE_TITLE, site_tabs

log = logging.getLogger(__name__)

PAGE_TITLE = "Carbon prices"
PAGE_FILE = "carbon-prices.html"
DATA_FILE = Path("data") / "carbon_prices.json"

DASHBOARD = "https://carbonpricingdashboard.worldbank.org/"
PRICE_PAGE = "https://carbonpricingdashboard.worldbank.org/compliance/price"
ABOUT_PAGE = "https://carbonpricingdashboard.worldbank.org/about-us"
REPORT = "https://www.worldbank.org/en/publication/state-and-trends-of-carbon-pricing"
ICAP_PRICES = "https://icapcarbonaction.com/ets-prices"
TERMS = "https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets"

# The dashboard's map gives one jurisdiction per instrument, which for instruments that cover
# several places is just one of them (the EU ETS shows as "Iceland"). These read better.
JURISDICTION = {
    "ETS_EU": "EU countries, Iceland, Liechtenstein and Norway",
    "ETS_RGGI": "North-eastern US states",
    "ETS_CN": "China",
}

TYPE = {"E": "ETS", "T": "Carbon tax"}

# Sub-national instruments have ids like ETS_CA_Quebec; the middle part names the country.
COUNTRY = {"CA": "Canada", "US": "United States", "CN": "China", "MX": "Mexico", "JP": "Japan"}


def country_of(uid: str) -> str | None:
    parts = uid.split("_")
    return COUNTRY.get(parts[1]) if len(parts) == 3 else None


class Blocked(Exception):
    """The dashboard turned the request away (bot protection or an HTTP error)."""


# ---------- reading the World Bank data ----------

def fix_text(s):
    """Undo text that was UTF-8 read as Windows-1252 ("PotosÃ­" -> "Potosí")."""
    if not isinstance(s, str) or "Ã" not in s:
        return s
    try:
        return s.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def rows_from_settings(cpd: dict) -> tuple[list[dict], int]:
    """Turn the dashboard's embedded settings (drupalSettings.carbon_pricing_dashboard) into rows."""
    chart = cpd["compliance_price_chart"]["values"]
    year = int(cpd.get("currentYear") or max(int(y) for v in chart.values() for y in v["data"]["price"]))
    raw = cpd.get("compliance_price_map_data") or {}
    maps = {m.get("uniqueId"): m for m in (raw.values() if isinstance(raw, dict) else raw) if isinstance(m, dict)}
    rows = []
    for uid, v in chart.items():
        m = maps.get(uid, {})
        share = (v["data"].get("percentage") or {}).get(str(year))
        rows.append({
            "id": uid, "n": v.get("name", uid), "j": m.get("Jurisdiction"),
            "t": "E" if v.get("instrument_type") == "ETS" else "T", "r": v.get("region"),
            "ig": m.get("Country income group"), "s": None if share in (None, "") else round(float(share), 3),
            "l": m.get("Pop-out text"),
            "p": {y: round(float(x), 2) for y, x in (v["data"].get("price") or {}).items() if x},
        })
    return rows, year


def parse_price_page(html: str) -> tuple[list[dict], int]:
    """Read the data embedded in the dashboard's compliance price page."""
    for m in re.finditer(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S):
        if "carbon_pricing_dashboard" not in m.group(1):
            continue
        settings = json.loads(m.group(1))
        return rows_from_settings(settings["carbon_pricing_dashboard"])
    raise ValueError("no carbon pricing data found in the page; was it the compliance price page?")


def parse_release(html: str) -> tuple[str | None, str | None]:
    """The data release named by the About page's download link, e.g. ("May 2026", url)."""
    m = re.search(r'href="([^"]*Download_data_([A-Za-z]+)_(\d{4})\.xlsx)"', html)
    if not m:
        return None, None
    url = m.group(1) if m.group(1).startswith("http") else DASHBOARD.rstrip("/") + "/" + m.group(1).lstrip("/")
    return f"{m.group(2).capitalize()} {m.group(3)}", url


def local_price(text: str | None) -> str | None:
    """'US$85 (€73) in 2026' -> '€73'. None when the dashboard gives no local price."""
    m = re.match(r"US\$[\d,.]*\s*\((.*)\) in \d{4}$", text or "")
    if not m or not re.search(r"[1-9]", m.group(1)):
        return None
    return re.sub(r"\s*\(Øre\)\s*", "", fix_text(m.group(1))).strip()  # "DKK (Øre)750" -> "DKK750"


def normalise(rows: list[dict], price_year: int, release: str | None, updated: dt.date,
              download: str | None = None) -> dict:
    """Rows in the dashboard's shape -> the dataset this page is built from."""
    out = []
    for r in rows:
        prices = {int(y): float(p) for y, p in (r.get("p") or {}).items() if p}
        now = prices.get(price_year)
        if now is not None:
            status = "active"
        elif r.get("s") is not None and not any(y >= price_year - 1 for y in prices):
            status = "no_price"  # listed for this year, but no price yet (India, Viet Nam, ...)
        else:
            status = "ended"
        out.append({
            "id": r["id"], "name": fix_text(r["n"]).strip(),
            "jurisdiction": fix_text(JURISDICTION.get(r["id"], r.get("j") or "")),
            "type": TYPE[r["t"]], "region": fix_text(r.get("r") or "Other"),
            "country": country_of(r["id"]), "income_group": r.get("ig"), "share_covered": r.get("s") if status != "ended" else None,
            "price": now, "local_price": local_price(r.get("l")) if status == "active" else None,
            "status": status, "since": min(prices) if prices else None,
            "last_year": max(prices) if prices else None,
            "prices": {str(y): prices[y] for y in sorted(prices)},
        })
    out.sort(key=lambda i: (i["status"] != "active", -(i["price"] or 0), i["name"]))
    return {"source": "World Bank Carbon Pricing Dashboard", "source_url": PRICE_PAGE,
            "release": release or f"{price_year} data", "download_url": download,
            "price_year": price_year, "updated": updated.isoformat(), "instruments": out}


# ---------- refreshing (best effort) ----------

def fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; climate-reg-radar; +https://github.com/rachexplores07/climate-reg-repo)",
        "Accept": "text/html,application/xhtml+xml"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise Blocked(f"HTTP {exc.code} from {url}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Blocked(f"could not reach {url}: {exc}") from exc
    if "_cf_chl_opt" in body or "Just a moment..." in body[:3000]:
        raise Blocked(f"{url} answered with a bot check")
    return body


def load(root: Path) -> dict | None:
    path = root / DATA_FILE
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_if_changed(root: Path, new: dict) -> bool:
    """Write the dataset, keeping the old 'updated' date when the World Bank figures are unchanged."""
    old = load(root)
    if old and old.get("instruments") == new["instruments"] and old.get("release") == new["release"]:
        log.info("World Bank data unchanged since %s", old.get("updated"))
        return False
    path = root / DATA_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    log.info("saved %d instruments (%s) to %s", len(new["instruments"]), new["release"], DATA_FILE)
    return True


def refresh(root: Path, today: dt.date | None = None) -> bool:
    """Try to download the latest data. Returns True if the saved data changed."""
    today = today or dt.date.today()
    try:
        rows, year = parse_price_page(fetch(PRICE_PAGE))
    except Blocked as exc:
        log.warning("Kept the saved carbon price data: %s. Refresh by hand with --from-html "
                    "(see README).", exc)
        return False
    release, download = None, None
    try:
        release, download = parse_release(fetch(ABOUT_PAGE))
    except Blocked as exc:
        log.warning("Could not read the release name: %s", exc)
    old = load(root) or {}
    return save_if_changed(root, normalise(rows, year, release or old.get("release"), today,
                                           download or old.get("download_url")))


def import_saved_page(root: Path, page: Path, release: str | None, today: dt.date | None = None) -> bool:
    rows, year = parse_price_page(page.read_text(encoding="utf-8", errors="replace"))
    old = load(root) or {}
    return save_if_changed(root, normalise(rows, year, release or old.get("release"), today or dt.date.today(),
                                           old.get("download_url")))


# ---------- the page ----------

def money(x: float | None) -> str:
    if x is None:
        return "–"
    return f"US${x:,.0f}" if x >= 10 else f"US${x:,.2f}".rstrip("0").rstrip(".")


def fmt_date(d: dt.date) -> str:
    return f"{d.day} {d:%B %Y}"


def sparkline(prices: dict[str, float], last_year: int, name: str) -> str:
    """A small line of the price by year, on the row's own scale, ending at the latest year."""
    pts = sorted((int(y), p) for y, p in prices.items())
    if len(pts) < 2:
        return '<span class="cp-na">–</span>'
    w, h, pad = 132, 30, 3
    y0, y1 = pts[0][0], max(last_year, pts[-1][0])
    hi = max(p for _, p in pts) or 1
    sx = lambda y: pad + (w - 2 * pad) * (y - y0) / max(1, y1 - y0)  # noqa: E731
    sy = lambda p: h - pad - (h - 2 * pad) * p / hi  # noqa: E731
    segs, cur, prev = [], [], None
    for y, p in pts:  # break the line where a year is missing
        if prev is not None and y != prev + 1:
            segs.append(cur)
            cur = []
        cur.append(f"{sx(y):.1f},{sy(p):.1f}")
        prev = y
    segs.append(cur)
    lines = "".join(f'<polyline points="{" ".join(s)}"/>' for s in segs if len(s) > 1)
    dots = "".join(f'<circle cx="{s[0].split(",")[0]}" cy="{s[0].split(",")[1]}" r="1.6"/>' for s in segs if len(s) == 1)
    ly, lp = pts[-1]
    hits = "".join(f'<rect x="{sx(y) - (w - 2 * pad) / max(1, y1 - y0) / 2:.1f}" y="0" '
                   f'width="{(w - 2 * pad) / max(1, y1 - y0):.1f}" height="{h}" data-y="{y}" data-p="{p}"/>'
                   for y, p in pts)
    label = f"{escape(name)}: {money(pts[0][1])} in {pts[0][0]}, {money(lp)} in {ly}"
    return (f'<svg class="cp-spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{label}">'
            f'<g class="ln">{lines}{dots}</g><circle class="end" cx="{sx(ly):.1f}" cy="{sy(lp):.1f}" r="3"/>'
            f'<circle class="hov" r="3.5" cx="-10" cy="-10"/><g class="hit">{hits}</g></svg>')


def _row(i: dict, top: float, year: int) -> str:
    st = i["status"]
    if st == "active":
        bar = f'<span class="cp-bar" style="width:{max(1.5, 100 * i["price"] / top):.1f}%"></span>'
        price = f'<span class="cp-p"><b>{money(i["price"])}</b>{bar}</span>'
    elif st == "no_price":
        price = '<span class="cp-tag">No price yet</span>'
    else:
        price = f'<span class="cp-tag">Ended · last {money(i["prices"][str(i["last_year"])])} in {i["last_year"]}</span>' \
            if i["last_year"] else '<span class="cp-tag">Ended</span>'
    sc = i["share_covered"]
    share = "–" if sc is None else ("&lt;1%" if sc < 0.005 else f"{sc * 100:.0f}%")
    where = ", ".join(x for x in (i["jurisdiction"], i.get("country")) if x and x not in i["name"])
    place = f'<span class="cp-j">{escape(where)}</span>' if where else ""
    search = " ".join(x for x in (i["name"], i["jurisdiction"], i.get("country"), i["region"], i["type"]) if x).lower()
    return (f'<tr data-type="{escape(i["type"])}" data-region="{escape(i["region"])}" data-status="{st}" '
            f'data-q="{escape(search)}" data-price="{i["price"] or 0}" data-share="{i["share_covered"] or 0}" '
            f'data-name="{escape(i["name"].lower())}" data-since="{i["since"] or 9999}"{" hidden" if st == "ended" else ""}>'
            f'<th scope="row"><span class="cp-n">{escape(i["name"])}</span>{place}</th>'
            f'<td><span class="cp-type">{escape(i["type"])}</span></td>'
            f'<td class="cp-reg">{escape(i["region"])}</td>'
            f'<td class="cp-pc">{price}</td>'
            f'<td class="cp-loc">{escape(i["local_price"] or "–")}</td>'
            f'<td class="cp-num">{share}</td>'
            f'<td class="cp-num">{i["since"] or "–"}</td>'
            f'<td>{sparkline(i["prices"], year, i["name"])}</td></tr>')


PAGE_CSS = """
.cp-lead{grid-template-columns:minmax(0,1fr) 280px}
.cp-lead p{margin:0 0 12px;max-width:70ch}
.cp-lead .meta a,.cp-note a{color:var(--accent)}
.cp-guides{display:flex;flex-wrap:wrap;gap:8px 18px;margin:14px 0 0;padding:0;list-style:none;font-size:14px;font-weight:600}
.cp-guides a{color:var(--accent);text-decoration:none;display:inline-flex;align-items:center;min-height:32px}
.cp-guides a:hover{text-decoration:underline}
.cp-tools{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:flex-end;padding:18px 0 12px}
.cp-tools input[type=search]{font:inherit;font-size:15px;color:var(--ink);background:var(--bg);border:1px solid var(--line);
border-radius:6px;min-height:44px;padding:8px 12px;width:240px}
.cp-tools .chk{flex-direction:row;align-items:center;gap:8px;min-height:44px;font-size:14px;color:var(--ink);cursor:pointer}
.cp-tools .chk input{width:18px;height:18px;accent-color:var(--accent)}
.cp-count{margin-left:auto;font-size:13px;color:var(--muted);align-self:center}
.cp-wrap{overflow-x:auto;border-top:1px solid var(--ink)}
table.cp{width:100%;border-collapse:collapse;font-size:14px;min-width:900px}
.cp thead th{font-size:12px;font-weight:600;color:var(--muted);text-align:left;padding:10px 10px 8px;border-bottom:1px solid var(--line);
white-space:nowrap;vertical-align:bottom}
.cp thead button{all:unset;cursor:pointer;display:inline-flex;gap:4px;align-items:center}
.cp thead button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.cp thead button::after{content:"";width:8px;font-size:10px}
.cp thead th[aria-sort=descending] button::after{content:"▼"}.cp thead th[aria-sort=ascending] button::after{content:"▲"}
.cp tbody th,.cp tbody td{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:middle;text-align:left;font-weight:400}
.cp tbody tr:hover{background:var(--paper)}
.cp tbody th{min-width:190px}.cp-n{font-weight:600;display:block}.cp-j{display:block;color:var(--muted);font-size:13px}
.cp-type{font-size:12px;font-weight:600;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:1px 6px;white-space:nowrap}
.cp-reg{color:var(--muted);font-size:13px;min-width:120px}
.cp-pc{width:30%;min-width:200px}
.cp-p{display:flex;align-items:center;gap:10px}.cp-p b{font-variant-numeric:tabular-nums;font-weight:600;min-width:58px;text-align:right}
.cp-bar{height:10px;background:var(--accent);border-radius:0 4px 4px 0;display:block;max-width:calc(100% - 68px)}
.cp-tag{font-size:13px;color:var(--muted)}
.cp-loc,.cp-num{font-variant-numeric:tabular-nums;white-space:nowrap}.cp-num{text-align:right!important}
.cp thead th.r{text-align:right}
.cp-spark{display:block;overflow:visible}.cp-spark .ln polyline{fill:none;stroke:var(--accent);stroke-width:1.6;stroke-linejoin:round;stroke-linecap:round}
.cp-spark .ln circle,.cp-spark .end{fill:var(--accent)}.cp-spark .hov{fill:var(--bg);stroke:var(--ink);stroke-width:1.5;visibility:hidden}.cp-spark:hover .hov{visibility:visible}
.cp-spark .hit rect{fill:transparent;cursor:crosshair}
.cp-na{color:var(--muted)}
.cp-tip{position:fixed;z-index:10;pointer-events:none;background:var(--ink);color:var(--bg);font-size:12px;padding:5px 8px;border-radius:5px;
white-space:nowrap;font-variant-numeric:tabular-nums;display:none}
.cp-empty{padding:24px 10px;color:var(--muted)}
.cp-note{font-size:13px;color:var(--muted);margin:14px 0 0;max-width:90ch}
@media (max-width:860px){.cp-lead{grid-template-columns:1fr}}
@media (max-width:600px){.cp-tools input[type=search]{width:100%}.cp-count{margin-left:0}}
"""

PAGE_JS = r"""
(() => {
const $ = q => document.querySelector(q), rows = [...document.querySelectorAll('#cp-body tr')];
const q = $('#cp-q'), ty = $('#cp-type'), rg = $('#cp-region'), ended = $('#cp-ended'), count = $('#cp-count'), empty = $('#cp-empty');
function apply() {
  const s = q.value.trim().toLowerCase(); let n = 0;
  for (const r of rows) {
    const show = (!s || r.dataset.q.includes(s)) && (ty.value === 'all' || r.dataset.type === ty.value)
      && (rg.value === 'all' || r.dataset.region === rg.value) && (ended.checked || r.dataset.status !== 'ended');
    r.hidden = !show; if (show) n++;
  }
  count.textContent = n + (n === 1 ? ' instrument' : ' instruments');
  empty.hidden = n > 0;
}
[q, ty, rg, ended].forEach(el => el.addEventListener('input', apply));
const body = $('#cp-body');
document.querySelectorAll('.cp thead button').forEach(b => b.addEventListener('click', () => {
  const th = b.closest('th'), key = th.dataset.key, num = key !== 'name';
  const dir = th.getAttribute('aria-sort') === 'descending' ? 'ascending' : th.getAttribute('aria-sort') === 'ascending' ? 'descending' : (num && key !== 'since' ? 'descending' : 'ascending');
  document.querySelectorAll('.cp thead th[aria-sort]').forEach(t => t.removeAttribute('aria-sort'));
  th.setAttribute('aria-sort', dir);
  const sign = dir === 'ascending' ? 1 : -1;
  rows.sort((a, b) => {
    const x = a.dataset[key], y = b.dataset[key];
    return sign * (num ? (+x) - (+y) : x.localeCompare(y));
  }).forEach(r => body.appendChild(r));
}));
const tip = $('#cp-tip');
const money = p => p >= 10 ? 'US$' + Math.round(p).toLocaleString('en') : 'US$' + (+p).toFixed(2).replace(/\.?0+$/, '');
document.querySelectorAll('.cp-spark').forEach(svg => {
  const hov = svg.querySelector('.hov'), ln = svg.querySelector('.ln');
  svg.querySelectorAll('.hit rect').forEach(r => r.addEventListener('mouseenter', e => {
    const x = +r.getAttribute('x') + +r.getAttribute('width') / 2;
    const pts = [...ln.querySelectorAll('polyline')].flatMap(l => l.getAttribute('points').split(' '))
      .concat([...ln.querySelectorAll('circle')].map(c => c.getAttribute('cx') + ',' + c.getAttribute('cy')));
    const pt = pts.map(s => s.split(',').map(Number)).reduce((a, b) => Math.abs(b[0] - x) < Math.abs(a[0] - x) ? b : a);
    hov.setAttribute('cx', pt[0]); hov.setAttribute('cy', pt[1]);
    tip.textContent = r.dataset.y + ': ' + money(+r.dataset.p) + ' per tonne';
    const b = svg.getBoundingClientRect(); tip.style.display = 'block';
    tip.style.left = Math.min(window.innerWidth - tip.offsetWidth - 8, b.left + pt[0] - tip.offsetWidth / 2) + 'px';
    tip.style.top = (b.top + pt[1] - 34) + 'px';
  }));
  svg.addEventListener('mouseleave', () => { tip.style.display = 'none'; hov.setAttribute('cx', -10); });
});
window.addEventListener('scroll', () => { tip.style.display = 'none'; }, {passive: true});
apply();
})();
"""


def page_html(data: dict) -> str:
    year = int(data["price_year"])
    items = data["instruments"]
    active = [i for i in items if i["status"] == "active"]
    prices = [i["price"] for i in active]
    top = max(prices) if prices else 1
    leader = max(active, key=lambda i: i["price"]) if active else None
    n_tax = sum(i["type"] == "Carbon tax" for i in active)
    n_ets = sum(i["type"] == "ETS" for i in active)
    over_50 = sum(p >= 50 for p in prices)
    updated = dt.date.fromisoformat(data["updated"])
    regions = sorted({i["region"] for i in items})
    region_opts = "".join(f'<option value="{escape(r)}">{escape(r)}</option>' for r in regions)
    body = "".join(_row(i, top, year) for i in items)
    download = (f' The same figures are in the World Bank\'s <a href="{escape(data["download_url"])}">Excel download</a>.'
                if data.get("download_url") else "")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(PAGE_TITLE)} · {escape(SITE_TITLE)}</title>
<meta name="description" content="Carbon tax and emissions trading (ETS) prices around the world, in US dollars per tonne, from the World Bank Carbon Pricing Dashboard.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Libre+Caslon+Text&display=swap">
<style>{CSS}{PAGE_CSS}</style></head><body><div class="wrap" id="top">
{site_tabs(PAGE_FILE)}
<header class="mast"><div><p class="kicker">{escape(SITE_TITLE)} · Carbon pricing tracker</p>
<h1>{escape(PAGE_TITLE)}</h1><div class="meta">Updated <time datetime="{updated.isoformat()}">{fmt_date(updated)}</time>
· World Bank data, {escape(data["release"])} release · Prices as of 1 April {year}</div></div></header>
<section class="lead cp-lead" aria-label="About this tracker">
<div><p id="note">What it costs to emit a tonne of carbon dioxide under each carbon tax and emissions trading system (ETS) in the world,
converted to US dollars so they can be compared.</p>
<p class="meta">Figures come from the <a href="{PRICE_PAGE}">World Bank Carbon Pricing Dashboard</a>. The World Bank updates them in full
each May with its <a href="{REPORT}">State and Trends of Carbon Pricing</a> report, and sometimes in between, so this page changes a few
times a year, not daily. For day-to-day ETS market prices, see the <a href="{ICAP_PRICES}">ICAP Allowance Price Explorer</a>.</p>
<ul class="cp-guides" aria-label="Guides"><li><a href="explainers.html#carbon-tax">What is a carbon tax? →</a></li>
<li><a href="explainers.html#ets">What is an ETS? →</a></li></ul></div>
<ul class="figs" aria-label="Figures for {year}">
<li><span>Instruments with a {year} price</span><b>{len(active)}</b></li>
<li><span>Carbon taxes</span><b>{n_tax}</b></li>
<li><span>ETSs</span><b>{n_ets}</b></li>
<li><span>Median price</span><b>{money(statistics.median(prices)) if prices else "–"}</b></li>
<li><span>US$50 or more</span><b>{over_50}</b></li>
<li><span>Highest{(" (" + escape(leader["jurisdiction"]) + ")") if leader else ""}</span><b>{money(top) if leader else "–"}</b></li>
</ul></section>
<div class="cp-tools controls" role="search">
<label>Search<input type="search" id="cp-q" placeholder="Country, state or system" autocomplete="off"></label>
<label>Type<select id="cp-type"><option value="all">Taxes and ETSs</option><option value="Carbon tax">Carbon taxes</option><option value="ETS">ETSs</option></select></label>
<label>Region<select id="cp-region"><option value="all">All regions</option>{region_opts}</select></label>
<label class="chk"><input type="checkbox" id="cp-ended">Show ended instruments</label>
<span class="cp-count" id="cp-count" aria-live="polite"></span>
</div>
<main class="cp-wrap"><table class="cp">
<caption class="sr-only" style="position:absolute;left:-9999px">Carbon prices by instrument, {year}, in US dollars per tonne of CO2e</caption>
<thead><tr><th scope="col" data-key="name"><button type="button">Instrument</button></th><th scope="col">Type</th><th scope="col">Region</th>
<th scope="col" data-key="price" aria-sort="descending"><button type="button">Price, US$ per tonne CO2e</button></th>
<th scope="col">Local currency</th>
<th scope="col" class="r" data-key="share"><button type="button">Emissions covered</button></th>
<th scope="col" class="r" data-key="since"><button type="button">Since</button></th>
<th scope="col">Price since start</th></tr></thead>
<tbody id="cp-body">{body}</tbody></table>
<p class="cp-empty" id="cp-empty" hidden>No instruments match. Try clearing the search or the filters.</p></main>
<p class="cp-note"><b>How to read this.</b> Prices are the World Bank's figures as of 1 April each year, converted to US dollars at the
exchange rate it uses, so a change can come from the currency as well as the price. ETS prices are market prices, which move daily;
tax rates are set by government and some instruments have several rates (the World Bank shows the main one).
"Emissions covered" is the share of the jurisdiction's greenhouse gas emissions that the instrument applies to; &lt;1% means the
World Bank gives it as zero, usually because the instrument is small. The trend line uses each instrument's own scale, so compare
levels with the price column, not the lines. Figures are shown as the World Bank publishes them, including year-to-year jumps that
may reflect a change of method.</p>
<div class="cp-tip" id="cp-tip" role="presentation"></div>
<footer><p>Source: The World Bank: <a href="{DASHBOARD}">Carbon Pricing Dashboard</a>, compliance instruments
(<a href="{PRICE_PAGE}">prices</a>, <a href="{ABOUT_PAGE}#download-data">about the data</a>), from the
<a href="{REPORT}">State and Trends of Carbon Pricing</a> series. Licensed under
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>; see the World Bank's
<a href="{TERMS}">terms of use for datasets</a>.{download}</p>
<p>Changes made: prices rounded to the cent, the latest year shown separately, place names tidied and a few
multi-country jurisdictions renamed. This site is not affiliated with or endorsed by the World Bank, which gives no warranty for the data.</p>
<p>Carbon credits and offsets are not included. New to the terms? <a href="explainers.html">Carbon Concepts 101</a> explains them in plain language.</p>
<p>Not financial or legal advice. Always check the primary source before acting on it.</p></footer>
</div><script>{PAGE_JS}</script></body></html>"""


def write_page(root: Path) -> Path | None:
    """Render data/carbon_prices.json into docs/carbon-prices.html and return its path."""
    data = load(root)
    if not data:
        log.warning("no %s yet; skipping the carbon prices page", DATA_FILE)
        return None
    out = root / "docs" / PAGE_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page_html(data), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="python -m radar.carbon_prices", description=__doc__.split("\n\n")[0])
    ap.add_argument("--refresh", action="store_true", help="try to download the latest World Bank data first")
    ap.add_argument("--from-html", type=Path, metavar="FILE",
                    help="import the dashboard's compliance price page, saved from a browser")
    ap.add_argument("--release", help='name of the data release, e.g. "May 2026" (with --from-html)')
    args = ap.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    if args.from_html:
        import_saved_page(root, args.from_html, args.release)
    elif args.refresh:
        refresh(root)
    out = write_page(root)
    if out:
        log.info("wrote %s", out.relative_to(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
