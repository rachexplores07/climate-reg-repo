import json
import sys
import types
from datetime import datetime, timezone

from radar import summarise
from radar.models import Item

LABELS = {"emissions_accounting": "Emissions accounting", "decarbonisation": "Decarbonisation"}
DESCS = {"emissions_accounting": "how emissions are measured", "decarbonisation": "how emissions are cut"}


def _item(title, category="emissions_accounting"):
    return Item(title=title, link=f"https://x/{title}", source="s", publisher="p",
                published=datetime.now(timezone.utc), description="desc text", category=category)


def _fake_client(replies, seen_prompts):
    class FakeMessages:
        def create(self, **kw):
            seen_prompts.append(kw["messages"][0]["content"])
            block = types.SimpleNamespace(type="text", text="```json\n" + json.dumps(replies.pop(0)) + "\n```")
            return types.SimpleNamespace(content=[block])
    return types.SimpleNamespace(Anthropic=lambda: types.SimpleNamespace(messages=FakeMessages()))


def test_ai_summaries_categories_and_notes(monkeypatch):
    a, b = _item("Scope 3 factors"), _item("Steel PPA")
    replies = [
        {"items": [
            {"id": a.id, "category": "emissions_accounting", "summary": "S1", "why_it_matters": "W1", "impact": "medium"},
            {"id": b.id, "category": "decarbonisation", "summary": "S2", "why_it_matters": "W2", "impact": "low"},
        ]},
        {"editor_note": "Big week.", "category_notes": {"emissions_accounting": "Factors.",
                                                        "decarbonisation": "Steel.", "made_up": "x"}},
    ]
    prompts = []
    monkeypatch.setitem(sys.modules, "anthropic", _fake_client(replies, prompts))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    note, notes, method = summarise.summarise([a, b], LABELS, DESCS, use_llm=True)
    assert (note, method) == ("Big week.", "llm")
    assert notes == {"emissions_accounting": "Factors.", "decarbonisation": "Steel."}  # unknown key dropped
    assert (a.summary, a.why_it_matters, a.impact) == ("S1", "W1", "medium")
    assert b.category == "decarbonisation" and b.ai_summary  # model moved it
    assert "how emissions are measured" in prompts[0]  # category definitions sent to the model


def test_invalid_category_from_model_is_ignored(monkeypatch):
    a = _item("x")
    replies = [{"items": [{"id": a.id, "category": "sport", "summary": "S", "why_it_matters": "W", "impact": "low"}]},
               {"editor_note": "n", "category_notes": {}}]
    monkeypatch.setitem(sys.modules, "anthropic", _fake_client(replies, []))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    summarise.summarise([a], LABELS, DESCS, use_llm=True)
    assert a.category == "emissions_accounting"


def test_falls_back_to_rules_when_ai_errors(monkeypatch):
    class Boom:
        def Anthropic(self):
            raise RuntimeError("network down")

    monkeypatch.setitem(sys.modules, "anthropic", Boom())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    it = _item("update")
    note, notes, method = summarise.summarise([it], LABELS, DESCS, use_llm=True)
    assert method == "rules" and it.summary == "desc text" and not it.ai_summary


def test_no_key_means_no_ai(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    _, _, method = summarise.summarise([_item("x")], LABELS, DESCS, use_llm=True)
    assert method == "rules"
