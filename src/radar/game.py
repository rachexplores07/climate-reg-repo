"""Build the Scope 1, 2 and 3 game (docs/scope-game.html) from content/game/scope-game.yaml.

Visitors play the new Head of Sustainability at a fictional company: they sort its activities into
scopes, work out tonnes from activity data and emission factors, then spend a budget to cut the
footprint. The page is self-contained (plain HTML, CSS and JS, no network calls besides the site's
fonts) and reuses the site's styles, so it follows light and dark mode.

Every number lives in the YAML file, so the company, factors and options can be changed there.
They are illustrative: the page says so.

    PYTHONPATH=src python -m radar.game
"""
from __future__ import annotations

import json
import logging
from html import escape
from pathlib import Path

import yaml

from .render import CSS, SITE_TITLE, site_tabs

log = logging.getLogger(__name__)

PAGE_TITLE = "The Scope 1, 2 and 3 game"
GAME_FILE = Path("content") / "game" / "scope-game.yaml"
JS = (Path(__file__).with_name("scope_game.js")).read_text(encoding="utf-8")


def load_game(root: Path) -> dict:
    data = yaml.safe_load((root / GAME_FILE).read_text(encoding="utf-8")) or {}
    for a in data.get("activities", []):
        if a.get("scope") not in (1, 2, 3):
            raise ValueError(f"{a.get('id')}: scope must be 1, 2 or 3")
        if a["scope"] == 3 and not a.get("category"):
            log.warning("%s: Scope 3 activity has no category", a.get("id"))
    return data


def footprint(game: dict) -> dict[int, float]:
    """Tonnes CO2e by scope, before any action (Scope 2 location-based = market-based here)."""
    by = {1: 0.0, 2: 0.0, 3: 0.0}
    for a in game["activities"]:
        by[a["scope"]] += a["amount"] * a["factor"] / 1000
    return by


GAME_CSS = """
.mast .figs{border-left:0;padding-left:0;display:flex;gap:28px}
.mast .figs li{flex-direction:column-reverse;align-items:flex-start;gap:0;border:0;padding:0}
.g-lead{grid-template-columns:minmax(0,1fr)}
.illus{margin:12px 0 0;font-size:14px;color:var(--muted);max-width:68ch}
.illus b{color:var(--ink);font-weight:600}
.g-steps{list-style:none;margin:0;padding:14px 0;display:flex;flex-wrap:wrap;gap:6px 26px;border-bottom:1px solid var(--line);font-size:14px;color:var(--muted)}
.g-steps li{display:flex;align-items:center;gap:8px;min-height:32px}
.g-steps .n{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:600;box-shadow:inset 0 0 0 1.5px var(--line)}
.g-steps li.on{color:var(--ink);font-weight:600}.g-steps li.on .n{background:var(--accent);color:var(--bg);box-shadow:none}
.g-steps li.past .n{background:var(--paper);color:var(--accent);box-shadow:none}
#game{padding:30px 0 20px;min-height:60vh}
.g-head{margin-bottom:22px}
.g-head .group{font-size:13px;font-weight:600;color:var(--accent);margin:0 0 6px}
.g-head h2{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:32px;line-height:1.15;margin:0;outline:0}
.g-head .short{font-family:"Libre Caslon Text",Georgia,serif;font-size:18px;line-height:1.55;margin:10px 0 0;max-width:64ch}
.m{color:var(--muted)}.sm{font-size:13px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.s1{--sc:var(--accent)}.s2{--sc:var(--c1)}.s3{--sc:var(--c3)}
.g-btn{font:inherit;font-size:15px;font-weight:600;min-height:44px;padding:9px 18px;border-radius:6px;cursor:pointer;
border:1px solid var(--line);background:var(--bg);color:var(--accent)}
.g-btn:hover{border-color:var(--accent)}
.g-btn.primary{background:var(--accent);border-color:var(--accent);color:var(--bg)}.g-btn.primary:hover{filter:brightness(1.1)}
.g-btn:disabled{opacity:.45;cursor:not-allowed;filter:none}
.g-btn.sm{min-height:40px;padding:6px 14px;font-size:14px}
.g-link{font:inherit;font-size:14px;background:none;border:0;color:var(--muted);text-decoration:underline;text-underline-offset:3px;cursor:pointer;min-height:40px;padding:0 6px}
/* round 1 */
.g-sort{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:32px;align-items:start}
.g-card{background:var(--paper);border-radius:10px;padding:26px 26px 22px}
.g-count{margin:0;font-size:13px;font-weight:600;color:var(--muted)}
.g-card h3{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:25px;line-height:1.25;margin:8px 0 6px;text-wrap:balance}
.g-detail{margin:0;color:var(--muted);font-size:15px}
.g-pick{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:20px}
.g-scope{font:inherit;text-align:left;cursor:pointer;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-top:4px solid var(--sc);
border-radius:6px;padding:12px 12px 14px;min-height:88px;display:flex;flex-direction:column;gap:4px}
.g-scope b{font-size:16px;color:var(--sc)}.g-scope span{font-size:13px;color:var(--muted);line-height:1.4}
.g-scope:hover:not(:disabled){border-color:var(--sc);border-top-color:var(--sc)}
.g-scope:disabled{cursor:default;opacity:.5}
.g-scope.right{opacity:1;box-shadow:0 0 0 2px var(--sc)}.g-scope.right b:after{content:"  ✓"}
.g-scope.wrong{opacity:1;border-style:dashed}.g-scope.wrong b:after{content:"  ✗ your pick";color:var(--high);font-weight:500;font-size:13px}
.g-fb{margin-top:18px;padding:14px 16px;border-radius:6px;background:var(--bg);border-left:4px solid var(--accent);font-size:15px}
.g-fb.no{border-left-color:var(--high)}
.g-fb p{margin:0 0 8px;max-width:70ch}
.g-verdict{font-weight:600}.g-fb.ok .g-verdict{color:var(--accent)}.g-fb.no .g-verdict{color:var(--high)}
.g-fb .g-btn{margin-top:6px}
.g-buckets{display:grid;gap:14px}
.g-bucket{border-top:3px solid var(--sc);padding-top:8px}
.g-bucket h4{margin:0 0 6px;font-size:14px;color:var(--sc)}
.g-bucket ul{list-style:none;margin:0;padding:0;font-size:14px}
.g-bucket li{padding:5px 0;border-bottom:1px solid var(--line)}
.g-bucket li.miss:after{content:" · you missed this";color:var(--high);font-size:12px}
.g-bucket .empty-b{color:var(--muted)}
.g-keys{font-size:13px;margin:18px 0 0}
/* round 2 */
.g-formula{background:var(--paper);border-radius:8px;padding:16px 20px;margin-bottom:18px;max-width:880px}
.g-formula .f{font-family:"Libre Caslon Text",Georgia,serif;font-size:21px;margin:0 0 4px}
.g-formula p{margin:0;font-size:14px}
.g-rows{border-top:1px solid var(--ink)}
.g-row{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr) minmax(0,1fr) minmax(0,1.25fr);gap:6px 20px;padding:11px 0;border-bottom:1px solid var(--line);font-size:14.5px;align-items:start}
.g-row-h{font-size:13px;font-weight:600;color:var(--muted);padding:8px 0}
.g-row.calc{background:var(--paper);margin:0 -12px;padding:14px 12px;border-radius:6px;border-bottom:0;margin-bottom:4px}
.g-a{display:flex;flex-direction:column;gap:3px}
.tag{font-style:normal;font-size:12px;font-weight:600;color:var(--sc)}
.g-n{font-variant-numeric:tabular-nums;color:var(--muted)}
.g-res b{font-variant-numeric:tabular-nums;font-size:16px}
.lab{display:none}.lab-in{display:block;font-size:13px;color:var(--muted);margin-bottom:4px}
.g-in{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.g-in input{font:inherit;font-size:16px;width:9em;min-height:40px;padding:6px 10px;border:1px solid var(--muted);border-radius:6px;background:var(--bg);color:var(--ink)}
.g-hint{margin:6px 0 0;font-size:13.5px;color:var(--high)}.g-hint:empty{display:none}
.ok-t{color:var(--accent);font-weight:600;font-size:13px}
.g-reveal{margin-top:26px;max-width:880px}
.g-reveal h3{font-family:"Libre Caslon Text",Georgia,serif;font-weight:400;font-size:24px;margin:0 0 12px;outline:0}
.g-guess{background:var(--paper);border-radius:8px;padding:18px 20px}
.g-guess label{font-size:13px;color:var(--muted)}
.g-range{display:flex;align-items:center;gap:16px;margin:6px 0 14px}
.g-range input{flex:1;accent-color:var(--accent);min-height:32px}
.g-range output{font-size:24px;font-weight:600;min-width:3.2em;font-variant-numeric:tabular-nums}
.g-bar{margin:10px 0}
.g-bar-l{margin:0 0 4px;font-size:13px;color:var(--muted)}
.g-bar-row{display:flex;align-items:center;gap:12px}
.g-bar-row b{font-variant-numeric:tabular-nums;font-size:15px;white-space:nowrap;min-width:5.5em;text-align:right}
.g-track{flex:1;display:flex;height:22px;background:var(--paper);border-radius:3px;overflow:hidden;gap:2px}
.seg{display:block;height:100%;background:var(--sc);transition:width .3s}
.g-legend{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:6px 24px;font-size:14px}
.g-legend li{display:flex;align-items:center;gap:6px}.g-legend b{font-variant-numeric:tabular-nums}
.sw{width:11px;height:11px;border-radius:2px;background:var(--sc);display:inline-block}
/* round 3 */
.g-cut{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:28px;align-items:start}
.g-opts{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.g-opt{border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--bg)}
.g-opt.on{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.g-toggle{font:inherit;text-align:left;width:100%;background:none;border:0;color:var(--ink);padding:14px 16px;cursor:pointer;display:flex;flex-direction:column;gap:6px}
.g-toggle:disabled{cursor:default}
.g-opt-top{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.g-opt-top b{flex:1;font-size:15px;line-height:1.35}.cost{flex:none;font-variant-numeric:tabular-nums;font-weight:600;color:var(--muted);white-space:nowrap}
.g-toggle .g-detail{font-size:13.5px}
.g-mark{font-size:13px;font-weight:600;color:var(--accent)}
.g-mark:before{content:"";display:inline-block;width:14px;height:14px;border:1.5px solid var(--accent);border-radius:3px;margin-right:7px;vertical-align:-2px}
.g-opt.on .g-mark:before{background:var(--accent);box-shadow:inset 0 0 0 2px var(--bg)}
.g-opt-fb{padding:10px 16px 14px;background:var(--paper);font-size:13.5px}
.g-opt-fb p{margin:0 0 6px}.g-opt-fb .eff{font-weight:600;color:var(--accent);font-variant-numeric:tabular-nums}
.flag{color:var(--high)}
.g-plan{position:sticky;top:12px;background:var(--paper);border-radius:10px;padding:18px 18px 20px}
.g-plan h3{margin:0 0 10px;font-size:16px}
.g-plan dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:6px 12px;margin:0 0 12px;font-size:14px}
.g-plan dt{color:var(--muted)}.g-plan dd{margin:0;font-weight:600;font-variant-numeric:tabular-nums;text-align:right}
.g-plan .g-bar-row b{min-width:4.8em;font-size:14px}
.g-plan .g-btn{width:100%;margin-top:8px}
.good{color:var(--accent)}.bad{color:var(--high)}
p.bad{margin:6px 0 0}
/* results */
.g-res-top{display:flex;flex-wrap:wrap;gap:20px 48px;align-items:center;margin-bottom:20px}
.g-score{text-align:left}
.g-score .n{font-family:"Libre Caslon Text",Georgia,serif;font-size:76px;line-height:1;margin:0;color:var(--accent)}
.g-score .of{margin:2px 0 0;color:var(--muted);font-size:14px}.g-score .rank{margin:6px 0 0;font-weight:600}
.g-break{list-style:none;margin:0;padding:0 0 0 24px;border-left:1px solid var(--line);min-width:260px}
.g-break li{display:flex;justify-content:space-between;gap:20px;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px;color:var(--muted)}
.g-break li:last-child{border-bottom:0}.g-break b{color:var(--ink);font-variant-numeric:tabular-nums}
#game > .g-fb{max-width:880px}
.g-learn{margin:26px 0 22px;max-width:76ch}
.g-learn h3{font-size:16px;margin:0 0 8px}.g-learn ul{margin:0 0 12px;padding-left:20px}.g-learn li{margin:0 0 6px}
.g-learn a{color:var(--accent);text-underline-offset:3px;font-weight:600}
@media (max-width:860px){.g-sort,.g-cut{grid-template-columns:1fr}.g-buckets{grid-template-columns:repeat(3,minmax(0,1fr))}
.g-plan{position:static;order:-1}
.g-row{grid-template-columns:1fr 1fr}.g-row .g-a,.g-row .g-res{grid-column:1/-1}.g-row-h{display:none}.lab{display:inline;color:var(--muted)}
.g-row .g-res .lab-in{display:block}}
@media (max-width:600px){.g-head h2{font-size:26px}.g-card{padding:20px 16px;margin-inline:-6px}.g-pick{grid-template-columns:1fr}.g-scope{min-height:0}
.g-buckets{grid-template-columns:1fr}.g-row{grid-template-columns:1fr}.mast .figs{gap:20px}.g-keys{display:none}}
@media (prefers-reduced-motion:reduce){.seg{transition:none}}
"""


def page_html(game: dict) -> str:
    data = json.dumps(game, ensure_ascii=False).replace("</", "<\\/")
    n = len(game.get("activities", []))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(PAGE_TITLE)} · {escape(SITE_TITLE)}</title>
<meta name="description" content="Try corporate emissions accounting yourself: sort a fictional company's activities into Scope 1, 2 and 3, work out its carbon footprint, then plan how to cut it.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Libre+Caslon+Text&display=swap">
<style>{CSS}{GAME_CSS}</style></head><body><div class="wrap" id="top">
{site_tabs("scope-game.html")}
<header class="mast"><div><p class="kicker">{escape(SITE_TITLE)} · Try it yourself</p>
<h1>{escape(PAGE_TITLE)}</h1><div class="meta">3 rounds · {n} activities · about 10 minutes</div></div>
<ul class="figs" aria-label="Your progress"><li><span>Round</span><b id="f-round">1 of 3</b></li>
<li><span>Score</span><b id="f-score">0</b></li><li><span id="f-inv-l">Activities sorted</span><b id="f-inv">0 of {n}</b></li></ul></header>
<section class="lead g-lead" aria-label="Your role">
<div><p id="note">{escape(str(game.get("intro", "")))}</p>
<p class="illus"><b>All numbers are illustrative.</b> The company is made up, and its emission factors are rounded examples in a realistic range,
not official values. Real inventories use published factors, such as national government databases, and the
<a href="https://ghgprotocol.org/corporate-standard" target="_blank" rel="noopener">GHG Protocol</a> rules.
New to scopes? <a href="explainers.html#scope-emissions">Read the two-minute guide first</a>.</p></div>
</section>
<ol class="g-steps" aria-label="Rounds"><li><span class="n">1</span>Sort the inventory</li><li><span class="n">2</span>Do the maths</li>
<li><span class="n">3</span>Cut the footprint</li><li><span class="n">✓</span>Results</li></ol>
<main id="game" aria-live="off"><noscript><p>This game needs JavaScript. The <a href="explainers.html#scope-emissions">Scope 1, 2 and 3 guide</a> covers the same ideas.</p></noscript></main>
<footer><p>A teaching game. The company, activities, emission factors, costs and savings are invented for illustration and simplified;
real accounting follows the GHG Protocol and uses published factors. Scope 2 is shown market-based unless stated.</p>
<p>The rules follow the GHG Protocol as it stands in late 2026: the Corporate Standard, the 2015 Scope 2 Guidance and the 2011
Scope 3 Standard. All three are being revised, with a joint GHG Protocol and ISO standard planned for 2028, so some rules,
especially for renewable energy certificates, may change.</p>
<p>Not advice. Always check the primary source before acting on it.</p></footer>
</div><script type="application/json" id="game-data">{data}</script><script>{JS}</script></body></html>"""


def write_game(root: Path) -> Path | None:
    """Render content/game/scope-game.yaml into docs/scope-game.html and return its path."""
    if not (root / GAME_FILE).is_file():
        return None
    out = root / "docs" / "scope-game.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page_html(load_game(root)), encoding="utf-8")
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    root = Path(__file__).resolve().parents[2]
    out = write_game(root)
    log.info("wrote %s", out.relative_to(root) if out else "nothing: no game file")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
