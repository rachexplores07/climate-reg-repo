import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from radar.__main__ import main
from radar.classify import Classifier, balance, dedupe
from radar.fetch import is_reputable
from radar.models import Item

import sample_feeds

ROOT = Path(__file__).resolve().parents[1]
TOPICS = yaml.safe_load((ROOT / "config/topics.yaml").read_text(encoding="utf-8"))
APPROVED = yaml.safe_load((ROOT / "config/publishers.yaml").read_text(encoding="utf-8"))["domains"]


def make(title, desc="", trust=2, link=None, domain="", vetted=True):
    return Item(title=title, link=link or f"https://x/{hash(title)}", source="s", publisher="p",
                published=datetime.now(timezone.utc), description=desc, trust=trust,
                domain=domain, vetted_feed=vetted)


def clf():
    return Classifier(TOPICS)


# ---------- categories ----------

def test_emissions_accounting_category():
    it = clf().classify(make("New GHG Protocol guidance on Scope 3 emission factors"))
    assert it.category == "emissions_accounting"


def test_decarbonisation_category():
    it = clf().classify(make("Steelmaker signs power purchase agreement to decarbonise plant",
                             "Renewable electricity for an electric arc furnace."))
    assert it.category == "decarbonisation"


def test_reporting_category_and_impact():
    it = clf().classify(make("CARB approves SB 253 reporting regulation"))
    assert it.category == "reporting_regulation" and it.impact == "high" and "US" in it.jurisdictions


def test_national_policy_category():
    it = clf().classify(make("Government submits new NDC with 2035 emissions target"))
    assert it.category == "national_policy"


def test_politics_without_climate_is_dropped():
    c = clf()
    assert not c.is_relevant(c.classify(make("Government minister resigns over budget row in parliament")))


def test_off_topic_story_is_dropped():
    c = clf()
    assert not c.is_relevant(c.classify(make("Retailer launches recycled packaging line")))


def test_capitalised_keywords_are_case_sensitive():
    it = clf().classify(make("Let us talk about the plan", "emissions"))
    assert "US" not in it.jurisdictions


def test_keywords_match_whole_words_only():
    it = clf().classify(make("Calcium carbonate prices rise"))
    assert it.category == ""


# ---------- reputable sources ----------

def test_publisher_allowlist():
    assert is_reputable(make("x", domain="uk.reuters.com", vetted=False), APPROVED)
    assert is_reputable(make("x", domain="carbonbrief.org", vetted=False), APPROVED)
    assert not is_reputable(make("x", domain="random-blog.example", vetted=False), APPROVED)
    assert not is_reputable(make("x", domain="notreuters.com", vetted=False), APPROVED)
    assert not is_reputable(make("x", domain="", vetted=False), APPROVED)
    assert is_reputable(make("x", vetted=True), APPROVED)  # hand-picked direct feed


# ---------- ranking ----------

def test_dedupe_keeps_most_trusted_copy():
    a = make("Commission adopts delay to ESRS timeline for wave-two companies", trust=3)
    b = make("Commission adopts delay to ESRS timeline for wave two companies", trust=1)
    kept = dedupe([a, b])
    assert len(kept) == 1 and kept[0].trust == 1


def test_balance_caps_each_category():
    items = [clf().classify(make(f"CSRD update number {i}")) for i in range(8)]
    items += [clf().classify(make("Scope 3 emission factor update"))]
    out = balance(items, list(TOPICS["categories"]), max_items=20, per_category=3)
    cats = [i.category for i in out]
    assert cats.count("reporting_regulation") == 3 and "emissions_accounting" in cats


# ---------- quality screen ----------

def test_vendor_marketing_is_excluded():
    assert clf().exclusion(make("IFS Launches New Solution to Manage Sustainability Data")) == "vendor_marketing"
    assert clf().exclusion(make("Firm appoints new Chief Sustainability Officer")) == "vendor_marketing"
    assert clf().exclusion(make("Join our webinar on Scope 3")) == "vendor_marketing"


def test_opinion_is_excluded_by_headline_or_link():
    assert clf().exclusion(make("Opinion: Why carbon markets need scale")) == "opinion"
    assert clf().exclusion(make("How to scale carbon markets", link="https://x.com/opinion/carbon")) == "opinion"


def test_regulator_launches_are_kept():
    assert clf().exclusion(make("European Commission launches new reporting platform for CSRD")) is None
    assert clf().exclusion(make("ISSB launches new tool for IFRS S2 preparers")) is None


def test_analysis_pieces_are_kept():
    assert clf().exclusion(make("Analysis: China's emissions fall for sixth quarter")) is None


# ---------- end to end ----------

def _site(tmp_path):
    html = (tmp_path / "docs/index.html").read_text(encoding="utf-8")
    raw = html.split('id="radar-data">', 1)[1].split("</script>", 1)[0]
    return html, json.loads(raw)


def test_end_to_end_offline(tmp_path):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    fixtures = sample_feeds.write(tmp_path / "fixtures")
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm", "--no-notify"]) == 0

    html, site = _site(tmp_path)
    assert "<title>Weekly Radar · The Climate Decoder</title>" in html
    assert 'id="year"' in html and 'id="week"' in html and 'id="place"' in html
    assert [c["label"] for c in site["categories"]] == [
        "Emissions accounting", "Decarbonisation", "Reporting & disclosure",
        "Carbon markets & pricing", "National policy & reports"]
    titles = [i["title"] for i in site["items"]]
    assert any("CBAM default values" in t for t in titles)       # Reuters: approved
    assert not any("anonymous blog" in t for t in titles)        # unapproved publisher
    assert not any("minister resigns" in t for t in titles)      # politics without climate
    assert not any("recycled packaging" in t for t in titles)    # off-topic
    assert not any("Launches New Solution" in t for t in titles) # vendor marketing
    assert not any("Old story" in t for t in titles)             # outside date window
    assert sum("ESRS reporting timeline" in t for t in titles) == 1  # duplicate collapsed

    def cat_of(start):
        return next(i["category"] for i in site["items"] if i["title"].startswith(start))
    assert cat_of("Example standard-setter") == "emissions_accounting"
    assert cat_of("Example steelmaker") == "decarbonisation"
    assert cat_of("Example government submits") == "national_policy"
    assert cat_of("EU approves CBAM") == "carbon_markets"
    assert "EU" in next(i for i in site["items"] if i["title"].startswith("EU approves CBAM"))["places"]

    week = next(iter(site["weeks"]))
    data = json.loads((tmp_path / f"docs/data/{week}.json").read_text(encoding="utf-8"))
    assert any(e["reason"] == "rule:vendor_marketing" for e in data["excluded"])

    # second run in the same week: nothing new, and the week's stories stay (no duplicates)
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm", "--no-notify"]) == 0
    _, site2 = _site(tmp_path)
    assert sorted(i["title"] for i in site2["items"]) == sorted(titles)


def test_page_combines_weeks_for_year_filter(tmp_path):
    from radar.render import collect_site_data
    d = tmp_path / "data"; d.mkdir()
    item = {"title": "t", "link": "https://a", "category": "carbon_markets", "published": "2025-12-01T00:00:00",
            "jurisdictions": ["EU"], "impact": "high", "summarised_by": "rules"}
    (d / "2025-W49.json").write_text(json.dumps({"week": "2025-W49", "items": [item]}))
    (d / "2026-W49.json").write_text(json.dumps({"week": "2026-W49", "items": [item, {"title": "old format"}]}))
    site = collect_site_data(d, {"carbon_markets": "Carbon markets"})
    assert sorted(site["weeks"]) == ["2025-W49", "2026-W49"]
    assert [i["week"] for i in site["items"]] == ["2025-W49", "2026-W49"]  # old-format item skipped


def test_ai_screen_removes_opinion_and_routine_company_news(tmp_path, monkeypatch):
    import sys, types

    class FakeMessages:
        def create(self, **kw):
            if kw["tool_choice"]["name"] == "record_summaries":
                stories = json.loads(kw["messages"][0]["content"].split("Stories:\n", 1)[1])
                out = [{"id": s["id"], "category": s["suggested_category"], "summary": "AI " + s["title"][:20],
                        "why_it_matters": "W", "impact": "medium",
                        "story_type": "opinion" if "CBAM" in s["title"] else
                                      "routine_company" if "steelmaker" in s["title"] else "regulation_policy"}
                       for s in stories]
                data = {"items": out}
            else:
                data = {"editor_note": "Note", "category_notes": {}}
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="tool_use", input=data)])

    monkeypatch.setitem(sys.modules, "anthropic",
                        types.SimpleNamespace(Anthropic=lambda: types.SimpleNamespace(messages=FakeMessages())))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    shutil.copytree(ROOT / "config", tmp_path / "config")
    fixtures = sample_feeds.write(tmp_path / "fixtures")
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-notify"]) == 0

    _, site = _site(tmp_path)
    titles = [i["title"] for i in site["items"]]
    assert not any("CBAM" in t for t in titles) and not any("steelmaker" in t for t in titles)
    assert site["items"] and all(i["ai"] for i in site["items"])
    week = next(iter(site["weeks"]))
    assert site["weeks"][week]["method"] == "llm"
    reasons = {e["reason"] for e in json.loads((tmp_path / f"docs/data/{week}.json").read_text())["excluded"]}
    assert {"ai:opinion", "ai:routine_company", "rule:vendor_marketing"} <= reasons


def test_rerun_in_same_week_adds_to_the_week(tmp_path):
    from radar.render import merge_week
    f = tmp_path / "w.json"
    f.write_text(json.dumps({"items": [{"id": "a"}], "method": "llm", "editor_note": "first",
                             "category_notes": {"x": "1"}, "excluded": []}))
    merged = merge_week(f, {"items": [{"id": "b"}], "method": "llm", "editor_note": "second",
                            "category_notes": {"y": "2"}, "excluded": []})
    assert [i["id"] for i in merged["items"]] == ["b", "a"]
    assert merged["category_notes"] == {"x": "1", "y": "2"}
    kept = merge_week(f, {"items": [], "method": "rules", "editor_note": "quiet", "category_notes": {}, "excluded": []})
    assert kept["editor_note"] == "first" and [i["id"] for i in kept["items"]] == ["a"]


def test_clean_summary_strips_boilerplate_and_flags_thin_items():
    from radar.render import clean_summary
    s, thin = clean_summary("Talks ran late The post COP31 Bulletin appeared first on Climate Home News .")
    assert s == "Talks ran late." and not thin
    s, thin = clean_summary("EFRAG is rethinking reliefs. The description is empty, so the specifics are unclear.")
    assert s == "EFRAG is rethinking reliefs." and thin
    assert clean_summary("") == ("", False)
    s, thin = clean_summary("Platts clarified its CBAM cost treatment. No description was provided, so the change is unknown.")
    assert s == "Platts clarified its CBAM cost treatment." and thin
    s, thin = clean_summary("SBTi published guidance. The input contains only the headline, so its contents cannot be confirmed.")
    assert s == "SBTi published guidance." and thin
    s, thin = clean_summary("S&P Global published a piece on ISSB adoption. The item provides only a headline, so the "
                            "jurisdictions cannot be confirmed from the available information.")
    assert s == "S&P Global published a piece on ISSB adoption." and thin
    s, thin = clean_summary("Thailand adopted IFRS S2 in 2026. Brazil is consulting on mandatory rules.")
    assert s == "Thailand adopted IFRS S2 in 2026. Brazil is consulting on mandatory rules." and not thin
