import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from radar.__main__ import main
from radar.classify import Classifier, dedupe
from radar.models import Item

import sample_feeds

ROOT = Path(__file__).resolve().parents[1]
TOPICS = yaml.safe_load((ROOT / "config/topics.yaml").read_text())


def make(title, desc="", trust=2, link=None):
    return Item(title=title, link=link or f"https://x/{hash(title)}", source="s", publisher="p",
                published=datetime.now(timezone.utc), description=desc, trust=trust)


def test_relevant_story_scores_and_tags():
    it = Classifier(TOPICS).classify(make("CARB approves SB 253 Scope 3 regulation"))
    assert "us_disclosure" in it.topics and "ghg_methodology" in it.topics
    assert it.impact == "high"
    assert "US" in it.jurisdictions


def test_off_topic_story_is_dropped():
    clf = Classifier(TOPICS)
    assert not clf.is_relevant(clf.classify(make("Retailer launches recycled packaging line")))


def test_consultation_is_medium_impact():
    it = Classifier(TOPICS).classify(make("EFRAG opens consultation on ESRS simplification"))
    assert it.impact == "medium"


def test_keywords_match_whole_words_only():
    # "CARB" must not match inside "carbonate"
    it = Classifier(TOPICS).classify(make("Calcium carbonate prices rise"))
    assert "us_disclosure" not in it.topics


def test_dedupe_keeps_most_trusted_copy():
    a = make("Commission adopts delay to ESRS timeline for wave-two companies", trust=3)
    b = make("Commission adopts delay to ESRS timeline for wave two companies", trust=1)
    kept = dedupe([a, b])
    assert len(kept) == 1 and kept[0].trust == 1


def test_end_to_end_offline(tmp_path):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    fixtures = sample_feeds.write(tmp_path / "fixtures")
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm"]) == 0

    html = (tmp_path / "docs/index.html").read_text()
    assert "SB 253" in html and "IFRS S2" in html
    assert "recycled packaging" not in html          # off-topic filtered
    assert "Old story" not in html                   # outside date window
    assert html.count("ESRS reporting timeline") == 1  # duplicate collapsed

    # second run in the same week: everything already seen
    assert main(["--root", str(tmp_path), "--fixtures", str(fixtures), "--no-llm"]) == 0
    assert "Nothing passed the relevance filter" in (tmp_path / "docs/index.html").read_text()
