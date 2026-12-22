from pathlib import Path

from radar.glossary import _pattern, load, terms_in

ROOT = Path(__file__).resolve().parents[1]


def test_capitals_only_for_acronyms_and_plurals_match():
    assert _pattern(["CBAM"]).search("EU CBAM rules") and not _pattern(["CBAM"]).search("cbam")
    assert _pattern(["heat pump"]).search("Heat pumps are spreading")
    assert not _pattern(["ETS"]).search("BETS and sets")
    assert _pattern(["net-zero"]).search("its net-zero goal") and not _pattern(["IMO"]).search("IMOX")


def test_project_glossary_loads_and_links_guides():
    g = load(ROOT)
    names = [t["term"] for t in g]
    assert "ISSB" in names and "CBAM" in names
    cbam = g[names.index("CBAM")]
    assert cbam["link"] == "explainers.html#cbam" and "imports" in cbam["plain"]  # reused from the guide
    assert all(t["plain"] for t in g)


def test_terms_in_story_order_and_limit():
    g = load(ROOT)
    found = [g[n]["term"] for n in terms_in("ISSB and ESRS rules; ESMA on net zero, SBTi and CBAM", g)]
    assert found[:3] == ["ISSB", "ESRS", "ESMA"] and len(found) == 4


def test_missing_glossary_is_empty(tmp_path):
    assert load(tmp_path) == []


def test_guide_links_point_to_real_guides():
    from radar.explainers import load as load_guides
    slugs = {e.slug for e in load_guides(ROOT / "content" / "explainers")}
    g = load(ROOT)
    linked = [t for t in g if t["link"]]
    assert linked and all(t["link"].split("#")[1] in slugs and t["guide"] for t in linked)
    assert not [t for t in g if t["term"] == "GRI"][0]["link"]  # no guide covers GRI yet
