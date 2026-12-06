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
.g-lead{grid-template-columns:minmax(0,1fr);gap:22px}
/* the value-chain scene */
.scene{margin:0;background:var(--paper);border-radius:10px;padding:20px 24px 12px;max-width:1100px}
.scene svg{display:block;width:100%;height:auto;overflow:visible}
.scene figcaption{margin:6px 4px 0}
.scene text{font:500 15px Inter,system-ui,sans-serif;fill:var(--muted)}.scene .mid{text-anchor:middle}
.scene .brk text{font-weight:600;font-size:14.5px}
.scene .ln{fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.scene .fillsoft{fill:var(--bg)}.scene .dot{fill:currentColor}
.scene .c0{color:var(--accent)}.scene .c1{color:var(--c1)}.scene .c3{color:var(--c3)}
.scene .c0t{fill:var(--accent)}.scene .c1t{fill:var(--c1)}.scene .c3t{fill:var(--c3)}
.scene .ground{stroke:var(--line);stroke-width:2}
.scene .sun{fill:var(--c3);opacity:.35}
.scene .smoke circle{fill:var(--muted);opacity:.35}
.scene .wire{stroke-dasharray:6 7}
/* icons */
.ic{display:inline-grid;place-items:center;flex:none;color:var(--accent)}
.ic svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round}
.ic.big{width:84px;height:84px;padding:14px;border-radius:50%;background:var(--bg);color:var(--ink)}
.ic.big.done{color:var(--sc);box-shadow:0 0 0 3px var(--sc)}
.ic.md{width:34px;height:34px;padding:6px;border-radius:8px;background:var(--paper)}
.ic.sm{width:22px;height:22px}
.g-card-top{display:flex;gap:20px;align-items:flex-start}.g-card-top h3{margin-top:4px}
.g-dots{display:flex;gap:5px;margin-bottom:16px}
.g-dots i{flex:1;height:5px;border-radius:3px;background:var(--line)}
.g-dots i.ok{background:var(--accent)}.g-dots i.no{background:var(--high)}.g-dots i.cur{background:var(--muted)}
.g-bucket li{display:flex;gap:8px;align-items:center}.g-bucket li .ic{color:var(--sc)}
.g-a{flex-direction:row!important;gap:10px!important;align-items:flex-start}.g-a .ic{margin-top:2px}.g-a>div{display:flex;flex-direction:column;gap:3px}
.g-opt-top .ic{align-self:flex-start}
/* waffle and top sources */
.g-waffle{margin:4px 0 10px}
.tiles{display:grid;grid-template-columns:repeat(20,minmax(0,1fr));gap:3px;max-width:560px}
.tiles i{aspect-ratio:1;border-radius:2px;background:var(--sc)}
.g-topw{margin-top:18px}
.g-top{list-style:none;margin:0;padding:0;max-width:760px}
.g-top li{display:grid;grid-template-columns:26px minmax(0,1fr) 28%;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line);font-size:14.5px}
.g-top .ic{color:var(--sc)}.g-top b{font-weight:600}
.g-top .mt{height:10px;background:var(--paper);border-radius:3px;overflow:hidden}
.g-top .fill{display:block;height:100%;background:var(--sc);transition:width .8s cubic-bezier(.2,.7,.2,1)}
/* score pop and badge */
.figs li{position:relative}
.pop{position:absolute;right:-6px;top:-8px;font-weight:700;color:var(--accent);font-size:15px;pointer-events:none}
.g-score{display:flex;align-items:center;gap:22px}
.g-badge svg{width:110px;height:auto;overflow:visible}
.g-badge .ring{fill:none;stroke-width:6}.g-badge .disc{stroke:none}.g-badge .rib{stroke-width:2.4;stroke-linejoin:round}
.g-badge .leaf{fill:none;stroke:var(--bg);stroke-width:4;stroke-linecap:round;stroke-linejoin:round}
.g-badge.gold{--m:light-dark(#b8860b,#e2b75a)}.g-badge.silver{--m:light-dark(#6b7278,#b5c0c3)}.g-badge.bronze{--m:light-dark(#9a5a2b,#d79a6a)}
.g-badge .ring{stroke:var(--m)}.g-badge .disc{fill:var(--m)}.g-badge .rib{fill:var(--paper);stroke:var(--m)}
@media (prefers-reduced-motion:no-preference){
.scene .smoke circle{animation:puff 3.6s ease-out infinite}.scene .smoke circle:nth-child(2){animation-delay:1.2s}.scene .smoke circle:nth-child(3){animation-delay:2.4s}
@keyframes puff{0%{transform:translateY(14px) scale(.4);opacity:0}30%{opacity:.4}100%{transform:translateY(-22px) scale(1.25);opacity:0}}
.scene .smoke circle{transform-box:fill-box;transform-origin:center}
.scene .bob{animation:bob 4s ease-in-out infinite}@keyframes bob{50%{transform:translateY(3px) rotate(.4deg)}}
.scene .drive{animation:drive 7s ease-in-out infinite}@keyframes drive{0%,10%{transform:translateX(-8px)}50%,60%{transform:translateX(34px)}100%{transform:translateX(-8px)}}
.scene .wire{animation:flow 1.4s linear infinite}@keyframes flow{to{stroke-dashoffset:-26}}
.scene .bolt{animation:blink 2.8s ease-in-out infinite}@keyframes blink{0%,70%,100%{opacity:1}80%{opacity:.25}}
.scene .bush{transform-box:fill-box;transform-origin:50% 100%;animation:sway 5s ease-in-out infinite}.scene .b2{animation-delay:-2s}@keyframes sway{50%{transform:rotate(2.5deg)}}
.g-card.enter{animation:enter .35s cubic-bezier(.2,.7,.2,1)}@keyframes enter{from{opacity:0;transform:translateY(10px)}}
.g-card.shake .g-scope.wrong{animation:shake .4s}@keyframes shake{25%{transform:translateX(-5px)}75%{transform:translateX(5px)}}
.ic.big.done{animation:pulse .5s}@keyframes pulse{40%{transform:scale(1.12)}}
.g-bucket li.new{animation:pop .45s cubic-bezier(.2,.7,.2,1.4)}@keyframes pop{from{opacity:0;transform:translateX(-12px) scale(.9)}}
.tiles i{animation:tile .35s backwards}@keyframes tile{from{opacity:0;transform:scale(.3)}}
.pop{animation:rise 1.1s ease-out forwards}@keyframes rise{from{opacity:0;transform:translateY(6px)}20%{opacity:1}to{opacity:0;transform:translateY(-22px)}}
.g-badge svg{animation:badge .7s cubic-bezier(.2,.7,.2,1.3)}@keyframes badge{from{opacity:0;transform:scale(.5) rotate(-12deg)}}
.g-opt-fb{animation:enter .3s}}
.g-lead > div{align-self:start}
.illus{margin:12px 0 0;font-size:14px;color:var(--muted);max-width:68ch}
.illus b{color:var(--ink);font-weight:600}
.board{padding:20px 0 18px;border-bottom:1px solid var(--line)}
.board-top{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.board h2{font-size:14px;font-weight:600;color:var(--muted);margin:0}
.board-total{margin:0;font-size:14px;color:var(--muted)}.board-total b{font-size:26px;color:var(--ink);font-variant-numeric:tabular-nums;margin-right:4px}
.sb-chart{position:relative;margin-top:26px}
.sb-marks{position:absolute;left:0;right:0;top:-22px;height:22px}
.sb-marks span{position:absolute;transform:translateX(-50%);font-size:12px;font-weight:600;color:var(--muted);white-space:nowrap}
.sb-marks span:after{content:"";position:absolute;left:50%;top:17px;height:30px;border-left:1.5px dashed var(--muted)}
.sb-track{display:flex;height:18px;background:var(--paper);border-radius:4px;overflow:hidden;box-shadow:inset 0 0 0 1px var(--line)}
.sb-track i{display:block;height:100%;width:0;transition:width .6s cubic-bezier(.2,.7,.2,1)}
.r1{background:var(--accent)}.r2{background:color-mix(in srgb,var(--accent) 65%,var(--bg))}.r3{background:color-mix(in srgb,var(--accent) 38%,var(--bg))}
.sb-track i+i{box-shadow:inset 2px 0 0 var(--bg)}
.sb-legend{list-style:none;margin:8px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:4px 22px;font-size:13px;color:var(--muted)}
.sb-legend li{display:flex;align-items:center;gap:6px}.sb-legend b{color:var(--ink);font-variant-numeric:tabular-nums;white-space:nowrap}
.sb-legend .sq{width:11px;height:11px;border-radius:2px;display:inline-block}
.sb-how{margin-top:12px;font-size:14px}
.sb-how summary{cursor:pointer;font-weight:600;color:var(--accent);min-height:32px;display:inline-flex;align-items:center}
.sb-how table{border-collapse:collapse;margin:8px 0;width:100%;max-width:820px}
.sb-how th,.sb-how td{text-align:left;padding:7px 12px 7px 0;border-bottom:1px solid var(--line);vertical-align:top}
.sb-how th{font-size:13px;color:var(--muted);font-weight:600}.sb-how .num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.sb-how p{margin:4px 0 0}
@media (max-width:600px){.sb-how table,.sb-how tbody,.sb-how tr,.sb-how td{display:block}.sb-how thead{display:none}
.sb-how tr{padding:6px 0;border-bottom:1px solid var(--line)}.sb-how td{border:0;padding:2px 0}.sb-how td[rowspan]{font-weight:600}.sb-how .num{text-align:left}}
@media (prefers-reduced-motion:reduce){.sb-track i{transition:none}}
.g-steps{list-style:none;margin:0;padding:14px 0;display:flex;flex-wrap:wrap;gap:6px 26px;border-bottom:1px solid var(--line);font-size:14px;color:var(--muted)}
.g-steps li{display:flex;align-items:center;gap:8px;min-height:32px}
.g-steps .n{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:600;box-shadow:inset 0 0 0 1.5px var(--line)}
.g-steps li.on{color:var(--ink);font-weight:600}.g-steps li.on .n{background:var(--accent);color:var(--bg);box-shadow:none}
.g-steps .restart{margin-left:auto}.g-steps .restart .g-link{color:var(--accent);font-weight:600}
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
@media (max-width:600px){.scene{margin-inline:-6px;padding:10px 6px 8px}.scene{overflow-x:auto;overscroll-behavior-x:contain}.scene svg{min-width:640px}.scene figcaption:after{content:" Swipe sideways to see all of it."}
.g-card-top{flex-direction:column;gap:10px}.ic.big{width:64px;height:64px;padding:11px}.tiles{grid-template-columns:repeat(16,minmax(0,1fr))}.g-top li{grid-template-columns:24px minmax(0,1fr)}.g-top .mt{grid-column:2}
.g-head h2{font-size:26px}.g-card{padding:20px 16px;margin-inline:-6px}.g-pick{grid-template-columns:1fr}.g-scope{min-height:0}
.g-buckets{grid-template-columns:1fr}.g-row{grid-template-columns:1fr}.mast .figs{gap:20px}.g-keys{display:none}}
@media (prefers-reduced-motion:reduce){.seg{transition:none}}
"""


SCENE = """<figure class="scene" aria-labelledby="scene-cap">
<svg viewBox="0 0 1000 270" role="img" aria-labelledby="scene-t" focusable="false"><title id="scene-t">Harbour Roasters' value chain:
coffee farms and shipping upstream (Scope 3), a power station supplying electricity (Scope 2), the roastery and vans the company runs (Scope 1),
and parcels to customers downstream (Scope 3)</title>
<g class="sky"><circle cx="930" cy="44" r="20" class="sun"/></g>
<path d="M0 214h1000" class="ground"/>
<!-- farm -->
<g transform="translate(40 120)" class="c3">
<path d="M0 94c20-10 40-10 60 0s40 10 60 0 40-10 60 0" class="ln"/>
<g class="bush"><path d="M40 94V54M40 70c-14 0-22-9-22-22 13 0 22 9 22 22zM40 62c0-15 9-24 24-24 0 15-9 24-24 24z" class="ln"/>
<circle cx="30" cy="80" r="4" class="dot"/><circle cx="52" cy="76" r="4" class="dot"/></g>
<g class="bush b2"><path d="M120 94V60M120 74c-12 0-19-8-19-19 11 0 19 8 19 19zM120 68c0-13 8-21 21-21 0 13-8 21-21 21z" class="ln"/>
<circle cx="112" cy="84" r="4" class="dot"/><circle cx="130" cy="82" r="4" class="dot"/></g></g>
<!-- ship -->
<g class="bob"><g transform="translate(230 150)" class="c3">
<path d="M0 30h120l-14 22H14z" class="ln fillsoft"/><rect x="14" y="10" width="24" height="20" class="ln"/><rect x="40" y="0" width="24" height="30" class="ln"/><rect x="66" y="14" width="24" height="16" class="ln"/>
</g></g>
<path d="M210 214c10-6 20-6 30 0s20 6 30 0 20-6 30 0 20 6 30 0 20-6 30 0" class="c3 ln wave"/>
<!-- power station and line -->
<g transform="translate(420 30)" class="c1">
<path d="M0 82h56V40l-14 10V40l-14 10V40L14 50V20H0z" class="ln fillsoft"/>
<path d="M90 82l14-62 14 62M96 54h16M92 70h24M100 30h8" class="ln"/>
<path d="M118 22c40 6 70 30 92 66" class="ln wire"/>
<path d="M150 34l-7 11h8l-6 11" class="ln bolt"/></g>
<!-- roastery -->
<g transform="translate(600 104)" class="c0">
<path d="M0 110V52l40-26v26l40-26v26l40-26v84z" class="ln fillsoft"/>
<path d="M100 26V0h14v34" class="ln"/>
<rect x="18" y="74" width="20" height="20" class="ln"/><rect x="54" y="74" width="20" height="36" class="ln"/><rect x="90" y="74" width="20" height="20" class="ln"/>
<g class="smoke"><circle cx="107" cy="-10" r="7"/><circle cx="114" cy="-24" r="9"/><circle cx="104" cy="-40" r="11"/></g></g>
<!-- van -->
<g class="drive"><g transform="translate(748 170)" class="c0">
<path d="M0 34V8h40v26M40 14h14l10 10v10h-6M14 34h24" class="ln fillsoft"/><circle cx="10" cy="36" r="6" class="ln wheel"/><circle cx="50" cy="36" r="6" class="ln wheel"/></g></g>
<!-- customers -->
<g transform="translate(880 132)" class="c3">
<path d="M0 82V36L40 6l40 30v46z" class="ln fillsoft"/><rect x="28" y="52" width="24" height="30" class="ln"/>
<path d="M-6 60l14-7 14 7v16l-14 7-14-7zM-6 60l14 7 14-7M8 67v16" class="ln parcel"/></g>
<!-- scope brackets -->
<g class="brk">
<path d="M30 236v8h340v-8" class="c3 ln"/><text x="200" y="264" class="c3t mid">Scope 3 · upstream</text>
<path d="M400 236v8h120v-8" class="c1 ln"/><text x="460" y="264" class="c1t mid">Scope 2</text>
<path d="M590 236v8h230v-8" class="c0 ln"/><text x="705" y="264" class="c0t mid">Scope 1 · Harbour's own</text>
<path d="M850 236v8h140v-8" class="c3 ln"/><text x="920" y="264" class="c3t mid">Scope 3 · downstream</text></g>
<g class="lbl"><text x="100" y="114" class="mid">Coffee farms</text><text x="290" y="136" class="mid">Shipping</text>
<text x="478" y="22" class="mid">Power station</text><text x="660" y="232" class="mid hide-sm">Roastery and cafés</text>
<text x="920" y="124" class="mid">Customers</text></g>
</svg>
<figcaption id="scene-cap" class="m sm">Harbour's footprint runs from the farms to its customers. Sort each part into a scope below.</figcaption>
</figure>"""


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
{SCENE}
</section>
<section class="board" aria-labelledby="board-h">
<div class="board-top"><h2 id="board-h">Scoreboard</h2><p class="board-total"><b id="sb-total">0</b> of 100 points</p></div>
<div class="sb-chart">
<div class="sb-marks" aria-hidden="true"><span style="left:60%">Silver 60</span><span style="left:85%">Gold 85</span></div>
<div class="sb-track" role="img" id="sb-track" aria-label="0 of 100 points">
<i id="sb-f1" class="r1"></i><i id="sb-f2" class="r2"></i><i id="sb-f3" class="r3"></i></div>
<ul class="sb-legend"><li><i class="sq r1"></i>Sort <b id="sb-1">0 / 36</b></li><li><i class="sq r2"></i>Maths <b id="sb-2">0 / 32</b></li><li><i class="sq r3"></i>Cut <b id="sb-3">0 / 32</b></li></ul>
</div>
<details class="sb-how"><summary>How to earn points</summary>
<table><thead><tr><th>Round</th><th>What you do</th><th class="num">Points</th></tr></thead><tbody>
<tr><td rowspan="1">1 · Sort the inventory</td><td>Each activity put in the right scope (12 activities)</td><td class="num">3 each · up to 36</td></tr>
<tr><td rowspan="2">2 · Do the maths</td><td>Each calculation right on the first try, or after a retry (3 calculations). "Show me" scores 0.</td><td class="num">8 or 4 each · up to 24</td></tr>
<tr><td>Guess Scope 3's share: within 5, 10 or 20 percentage points</td><td class="num">8, 5 or 2</td></tr>
<tr><td rowspan="2">3 · Cut the footprint</td><td>Progress toward the board's 20% target</td><td class="num">up to 24</td></tr>
<tr><td>Credibility: lose 4 for each move that cuts on paper only</td><td class="num">up to 8</td></tr>
</tbody></table>
<p class="m sm">Badges: bronze under 60, silver from 60, gold from 85.</p></details>
</section>
<ol class="g-steps" aria-label="Rounds"><li><span class="n">1</span>Sort the inventory</li><li><span class="n">2</span>Do the maths</li>
<li><span class="n">3</span>Cut the footprint</li><li><span class="n">✓</span>Results</li>
<li class="restart"><button type="button" id="restart" class="g-link">Start over</button></li></ol>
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
