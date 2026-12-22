import json
import sys
import types
from datetime import datetime, timezone

import pytest

from radar import summarise
from radar.models import Item

LABELS = {"emissions_accounting": "Emissions accounting", "decarbonisation": "Decarbonisation"}
DESCS = {"emissions_accounting": "how emissions are measured", "decarbonisation": "how emissions are cut"}


def _item(title, category="emissions_accounting"):
    return Item(title=title, link=f"https://x/{title}", source="s", publisher="p",
                published=datetime.now(timezone.utc), description="desc text", category=category)


def tool_reply(data):
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="tool_use", name="t", input=data)])


def text_reply(text):
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=text)])


def install_fake(monkeypatch, replies, calls=None):
    class FakeMessages:
        def create(self, **kw):
            if calls is not None:
                calls.append(kw)
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
    fake = types.SimpleNamespace(Anthropic=lambda: types.SimpleNamespace(messages=FakeMessages()))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")


def test_ai_summaries_via_tool(monkeypatch):
    a, b = _item("Scope 3 factors"), _item("Steel PPA")
    calls = []
    install_fake(monkeypatch, [
        tool_reply({"items": [
            {"id": a.id, "category": "emissions_accounting", "summary": "S1", "why_it_matters": "W1", "impact": "medium"},
            {"id": b.id, "category": "decarbonisation", "summary": "S2", "why_it_matters": "W2", "impact": "low"}]}),
        tool_reply({"editor_note": "Big week.", "category_notes": {
            "emissions_accounting": "Factors.", "decarbonisation": "Steel.", "made_up": "x"}}),
    ], calls)

    note, notes, method = summarise.summarise([a, b], LABELS, DESCS, use_llm=True)
    assert (note, method) == ("Big week.", "llm")
    assert notes == {"emissions_accounting": "Factors.", "decarbonisation": "Steel."}  # unknown key dropped
    assert (a.summary, a.why_it_matters, a.impact) == ("S1", "W1", "medium")
    assert b.category == "decarbonisation" and b.ai_summary  # model moved it
    assert calls[0]["tool_choice"] == {"type": "tool", "name": "record_summaries"}  # structured output forced
    assert "how emissions are measured" in calls[0]["messages"][0]["content"]


def test_text_reply_with_preamble_still_parses(monkeypatch):
    # what happened on the first live run: prose before the JSON
    a = _item("x")
    install_fake(monkeypatch, [
        text_reply('Here are the summaries:\n{"items": [{"id": "%s", "category": "emissions_accounting", '
                   '"summary": "S", "why_it_matters": "W", "impact": "low"}]}\nHope this helps!' % a.id),
        text_reply('```json\n{"editor_note": "N", "category_notes": {}}\n```'),
    ])
    note, _, method = summarise.summarise([a], LABELS, DESCS, use_llm=True)
    assert method == "llm" and a.summary == "S" and note == "N"


def test_one_failed_batch_keeps_the_rest(monkeypatch):
    monkeypatch.setattr(summarise, "BATCH", 1)
    a, b = _item("a"), _item("b")
    install_fake(monkeypatch, [
        RuntimeError("timeout"),
        tool_reply({"items": [{"id": b.id, "category": "emissions_accounting", "summary": "S",
                               "why_it_matters": "W", "impact": "low"}]}),
        RuntimeError("the retry fails too"),
        RuntimeError("notes failed too"),
    ])
    note, notes, method = summarise.summarise([a, b], LABELS, DESCS, use_llm=True)
    assert method == "llm"
    assert not a.ai_summary and a.summary == "desc text"
    assert b.ai_summary and b.summary == "S"
    assert "relevant updates" in note and notes == {}  # rule-based note when the notes call fails


def test_invalid_category_from_model_is_ignored(monkeypatch):
    a = _item("x")
    install_fake(monkeypatch, [
        tool_reply({"items": [{"id": a.id, "category": "sport", "summary": "S", "why_it_matters": "W", "impact": "low"}]}),
        tool_reply({"editor_note": "n", "category_notes": {}}),
    ])
    summarise.summarise([a], LABELS, DESCS, use_llm=True)
    assert a.category == "emissions_accounting"


def test_total_failure_is_reported_as_llm_failed(monkeypatch):
    install_fake(monkeypatch, [text_reply("Sorry, I can't help with that.")])
    it = _item("update")
    _, _, method = summarise.summarise([it], LABELS, DESCS, use_llm=True)
    assert method == "llm_failed" and it.summary == "desc text" and not it.ai_summary


def test_no_key_means_no_ai(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    _, _, method = summarise.summarise([_item("x")], LABELS, DESCS, use_llm=True)
    assert method == "rules"


def test_json_extraction_errors_clearly():
    with pytest.raises(ValueError, match="no JSON object"):
        summarise._json("no data here")


def test_skipped_stories_are_retried(monkeypatch):
    # what happened in week 49: a batch came back without some stories, and they kept feed text
    a, b = _item("a"), _item("b")
    install_fake(monkeypatch, [
        tool_reply({"items": [{"id": a.id, "category": "emissions_accounting", "summary": "SA",
                               "why_it_matters": "W", "impact": "low"}]}),
        tool_reply({"items": json.dumps([{"id": b.id, "category": "emissions_accounting", "summary": "SB",
                                          "why_it_matters": "W", "impact": "low"}])}),  # list sent as a string
        tool_reply({"editor_note": "n", "category_notes": {}}),
    ])
    summarise.summarise([a, b], LABELS, DESCS, use_llm=True)
    assert (a.summary, b.summary) == ("SA", "SB") and b.ai_summary


def search_reply(text, stop="end_turn"):
    ns = types.SimpleNamespace
    return ns(stop_reason=stop, container=None, content=[
        ns(type="text", text="Let me search for that."), ns(type="server_tool_use"),
        ns(type="web_search_tool_result"), ns(type="text", text=text)])


def test_headline_only_stories_are_looked_up(monkeypatch):
    bare, found, rich = _item("bare"), _item("found"), _item("rich")
    bare.description = found.description = ""
    bare.domain, found.domain = "edie.net", "canarymedia.com"
    rich.description = " ".join(["word"] * 40)
    calls = []
    install_fake(monkeypatch, [search_reply("NOT_FOUND"), search_reply("The council approved the rule on 3 December.")], calls)
    assert summarise.add_details([bare, found, rich]) == 1
    assert bare.description == "" and found.description == "The council approved the rule on 3 December."
    assert len(calls) == 2  # the story with a full description is not looked up
    assert calls[1]["tools"][0]["allowed_domains"] == ["canarymedia.com"]


def test_lookup_without_a_search_is_ignored(monkeypatch):
    it = _item("x"); it.description = ""; it.domain = "edie.net"
    install_fake(monkeypatch, [text_reply("It is probably about carbon.")])
    assert summarise.add_details([it]) == 0 and it.description == ""


def test_lookups_stop_when_search_is_unavailable(monkeypatch):
    items = [_item(str(n)) for n in range(6)]
    for it in items:
        it.description, it.domain = "", "edie.net"
    calls = []
    install_fake(monkeypatch, [RuntimeError("web search not enabled")] * 6, calls)
    assert summarise.add_details(items) == 0 and len(calls) == 3


def test_truncated_feed_text_counts_as_thin():
    full = " ".join(["word"] * 40)
    assert summarise._needs_details("") and summarise._needs_details(full + " …")
    assert summarise._needs_details(full + " [...]") and not summarise._needs_details(full + ".")


def test_key_points_are_kept_and_capped(monkeypatch):
    a, b = _item("a"), _item("b")
    install_fake(monkeypatch, [
        tool_reply({"items": [
            {"id": a.id, "category": "emissions_accounting", "summary": "S", "why_it_matters": "W", "impact": "low",
             "key_points": ["86 issuers reviewed", " ", "40% matched the definition", "3", "4", "5", "6"]},
            {"id": b.id, "category": "emissions_accounting", "summary": "S", "why_it_matters": "W", "impact": "low",
             "key_points": "not a list"}]}),
        tool_reply({"editor_note": "n", "category_notes": {}}),
    ])
    summarise.summarise([a, b], LABELS, DESCS, use_llm=True)
    assert a.key_points == ["86 issuers reviewed", "40% matched the definition", "3", "4", "5"]
    assert b.key_points == []


def test_paywalled_or_unknown_publishers_are_never_looked_up(monkeypatch):
    paid, unknown, free = _item("paid"), _item("unknown"), _item("free")
    for it in (paid, unknown, free):
        it.description = ""
    paid.domain, free.domain = "uk.ft.com", "edie.net"
    calls = []
    install_fake(monkeypatch, [search_reply("Facts.")], calls)
    assert summarise.add_details([paid, unknown, free], paywalled=["ft.com"]) == 1
    assert free.description == "Facts." and paid.description == unknown.description == ""
    assert len(calls) == 1 and calls[0]["tools"][0]["allowed_domains"] == ["edie.net"]
