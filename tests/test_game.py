from pathlib import Path

from radar.game import footprint, load_game, page_html, write_game
from radar.explainers import load, page_html as explainers_html

ROOT = Path(__file__).resolve().parents[1]


def test_game_data_is_consistent():
    g = load_game(ROOT)
    acts, opts = g["activities"], g["actions"]
    assert len({a["id"] for a in acts}) == len(acts) and len({o["id"] for o in opts}) == len(opts)
    assert {a["scope"] for a in acts} == {1, 2, 3}
    assert sorted(a["scope"] for a in acts if a.get("calc")) == [1, 2, 3], "one worked example per scope"
    assert all(a.get("category") for a in acts if a["scope"] == 3)
    ids = {o["id"] for o in opts}
    assert all(set(o.get("excludes", [])) <= ids for o in opts)
    by = footprint(g)
    assert by[3] > by[1] + by[2], "Scope 3 should dominate, as the game's lesson says"
    # the target must be reachable within budget without certificates or credits
    clean = [o for o in opts if not o.get("flag") and not o.get("offsets")]
    best, budget = 0.0, g["budget"]
    for o in sorted(clean, key=lambda o: -(abs(o.get("s1", 0)) + abs(o.get("s3", 0)) + (1120 if o.get("zero_electricity") else 0)) / o["cost"]):
        if o["cost"] <= budget:
            budget -= o["cost"]
            best += -o.get("s1", 0) - o.get("s3", 0) + (sum(a["amount"] * a["factor"] / 1000 for a in g["activities"] if a.get("electricity")) if o.get("zero_electricity") else 0)
    assert best >= sum(by.values()) * g["target_pct"] / 100


def test_page_is_self_contained_and_labelled(tmp_path):
    html = page_html(load_game(ROOT))
    assert "All numbers are illustrative" in html and 'id="game-data"' in html
    assert 'href="scope-game.html" aria-current="page"' in html
    assert "</script" not in html.split('id="game-data">', 1)[1].split("</script>", 1)[0]


def test_game_is_linked_from_the_concepts_page():
    found = load(ROOT / "content/explainers")
    html = explainers_html(found)
    assert 'href="scope-game.html"' in html
    scope = next(e for e in found if e.slug == "scope-emissions")
    assert "scope-game.html" in scope.body


def test_write_game_skips_when_no_file(tmp_path):
    assert write_game(tmp_path) is None
