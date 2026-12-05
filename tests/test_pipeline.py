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


# ---------- end to end ----------

def test_end_to_end_offline(tmp_path):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    fixtures = sample_feeds.write(tmp_path / "fixtures")
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm", "--no-notify"]) == 0

    html = (tmp_path / "docs/index.html").read_text(encoding="utf-8")
    for label in ("Emissions accounting", "Decarbonisation", "Reporting &amp; disclosure",
                  "Carbon markets &amp; pricing", "National policy &amp; reports"):
        assert label in html
    assert "CBAM default values" in html            # Reuters: approved
    assert "anonymous blog" not in html             # unapproved publisher
    assert "minister resigns" not in html           # politics without climate
    assert "recycled packaging" not in html         # off-topic
    assert "Old story" not in html                  # outside date window
    assert html.count("ESRS reporting timeline") == 1  # duplicate collapsed

    data = json.loads(next((tmp_path / "docs/data").glob("*.json")).read_text(encoding="utf-8"))
    def cat_of(start):
        return next(i["category"] for i in data["items"] if i["title"].startswith(start))
    assert cat_of("Example standard-setter") == "emissions_accounting"
    assert cat_of("Example steelmaker") == "decarbonisation"
    assert cat_of("Example government submits") == "national_policy"
    assert cat_of("EU approves CBAM") == "carbon_markets"

    # second run in the same week: everything already seen
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm", "--no-notify"]) == 0
    assert "Nothing passed the relevance filter" in (tmp_path / "docs/index.html").read_text(encoding="utf-8")
