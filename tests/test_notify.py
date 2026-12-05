import json
from datetime import datetime, timezone

from radar import notify
from radar.models import Item


LABELS = {"emissions_accounting": "Emissions accounting", "decarbonisation": "Decarbonisation"}


def _item(title, impact="high", why="Affects Scope 3 reporting.", category="emissions_accounting"):
    return Item(title=title, link=f"https://x.org/{abs(hash(title))}?a=1&b=2", source="s",
                publisher="Pub & Co", published=datetime.now(timezone.utc), description="",
                impact=impact, why_it_matters=why, category=category)


def test_grouped_by_category_in_config_order():
    items = [_item("Heat pumps", category="decarbonisation"), _item("Scope 3 factors")]
    m = notify.build_messages("W", "n", items, None, LABELS)[0]
    assert m.index("Emissions accounting") < m.index("Scope 3 factors") < m.index("Decarbonisation") < m.index("Heat pumps")


def test_message_has_escaped_html_and_link():
    msgs = notify.build_messages("2026-W49", "Busy week <3", [_item("CARB & SB 253")], "https://me.github.io/r/", LABELS)
    assert len(msgs) == 1
    m = msgs[0]
    assert "CARB &amp; SB 253" in m and "Busy week &lt;3" in m and "Pub &amp; Co" in m
    assert "a=1&amp;b=2" in m
    assert "Read the full digest" in m


def test_fyi_items_are_counted_not_listed_by_default():
    items = [_item("Big rule"), _item("Side story", impact="low")]
    m = notify.build_messages("W", "n", items, None)[0]
    assert "Side story" not in m and "+ 1 FYI item on the full page" in m
    m2 = notify.build_messages("W", "n", items, None, LABELS, include_fyi=True)[0]
    assert "Side story" in m2


def test_long_digest_is_split_under_limit():
    items = [_item(f"Story number {i} " + "x" * 150) for i in range(60)]
    msgs = notify.build_messages("W", "n", items, "https://u")
    assert len(msgs) > 1
    assert all(len(m) <= 4096 for m in msgs)
    assert "Read the full digest" in msgs[-1]


def test_skips_when_not_configured(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert notify.send_telegram("W", "n", [_item("a")]) is False


def test_sends_to_bot_api(monkeypatch):
    sent = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b'{"ok": true}'

    def fake_urlopen(req, timeout):
        sent.append((req.full_url, json.loads(req.data)))
        return Resp()

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "@mychannel")
    monkeypatch.setenv("GITHUB_REPOSITORY", "Jane/climate-reg-radar")
    assert notify.send_telegram("W", "n", [_item("a")]) is True
    url, body = sent[0]
    assert url == "https://api.telegram.org/bot123:ABC/sendMessage"
    assert body["chat_id"] == "@mychannel" and body["parse_mode"] == "HTML"
    assert "https://jane.github.io/climate-reg-radar/" in body["text"]


def test_send_failure_does_not_raise(monkeypatch):
    def boom(req, timeout):
        raise OSError("network down")
    monkeypatch.setattr(notify.urllib.request, "urlopen", boom)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")
    assert notify.send_telegram("W", "n", [_item("a")]) is False
