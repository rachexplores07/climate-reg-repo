import json
import sys
import types
from datetime import datetime, timezone

from radar import summarise
from radar.models import Item


def _item(title):
    return Item(title=title, link=f"https://x/{title}", source="s", publisher="p",
                published=datetime.now(timezone.utc), description="desc text", topics=["issb"])


def test_llm_output_is_parsed_and_applied(monkeypatch):
    it = _item("ISSB amends IFRS S2")
    reply = {"items": [{"id": it.id, "summary": "S", "why_it_matters": "W", "impact": "high"}],
             "editor_note": "Big week."}

    class FakeMessages:
        def create(self, **kw):
            assert "IFRS S2" in kw["messages"][0]["content"]
            block = types.SimpleNamespace(type="text", text="```json\n" + json.dumps(reply) + "\n```")
            return types.SimpleNamespace(content=[block])

    fake = types.SimpleNamespace(Anthropic=lambda: types.SimpleNamespace(messages=FakeMessages()))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    note, method = summarise.summarise([it], {"issb": "ISSB"}, use_llm=True)
    assert (note, method) == ("Big week.", "llm")
    assert (it.summary, it.why_it_matters, it.impact) == ("S", "W", "high")


def test_falls_back_to_rules_when_llm_errors(monkeypatch):
    class Boom:
        def Anthropic(self):
            raise RuntimeError("network down")

    monkeypatch.setitem(sys.modules, "anthropic", Boom())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    it = _item("ISSB update")
    note, method = summarise.summarise([it], {"issb": "ISSB"}, use_llm=True)
    assert method == "rules" and it.summary == "desc text"


def test_no_key_means_no_llm(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    _, method = summarise.summarise([_item("x")], {"issb": "ISSB"}, use_llm=True)
    assert method == "rules"
