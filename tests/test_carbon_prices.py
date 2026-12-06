import datetime as dt
import json
from pathlib import Path

from radar import carbon_prices as cp

ROOT = Path(__file__).resolve().parents[1]

# A cut-down copy of the settings the dashboard embeds in its compliance price page.
SETTINGS = {"carbon_pricing_dashboard": {
    "currentYear": "2026",
    "compliance_price_chart": {"values": {
        "ETS_EU": {"name": "EU ETS", "instrument_type": "ETS", "region": "Europe & Central Asia",
                   "data": {"price": {"2024": 61.301547, "2025": 73.8978, "2026": 84.890575},
                            "percentage": {"2026": "0.362704721"}}},
        "Tax_MX_SLP": {"name": "San Luis PotosÃ­ carbon tax", "instrument_type": "Carbon tax",
                       "region": "Latin America & Caribbean",
                       "data": {"price": {"2025": 16.67, "2026": 19.76}, "percentage": {"2026": "0"}}},
        "Tax_CA_BC": {"name": "BC carbon tax", "instrument_type": "Carbon tax", "region": "North America",
                      "data": {"price": {"2023": 48.03, "2024": 58.94, "2025": 0, "2026": 0}, "percentage": {"2026": None}}},
        "ETS_IN": {"name": "India ETS", "instrument_type": "ETS", "region": "South Asia",
                   "data": {"price": {"2026": 0}, "percentage": {"2026": "0.11"}}},
    }},
    "compliance_price_map_data": {
        "0": {"uniqueId": "ETS_EU", "Jurisdiction": "Iceland", "Pop-out text": "US$85 (€73) in 2026", "Country income group": "High income"},
        "1": {"uniqueId": "Tax_MX_SLP", "Jurisdiction": "San Luis PotosÃ­", "Pop-out text": "US$20 (MXN352) in 2026"},
        "2": {"uniqueId": "ETS_IN", "Jurisdiction": "India", "Pop-out text": "US$ (INR0) in 2026"},
    },
}}


def page(settings=SETTINGS):
    blob = json.dumps(settings).replace("</", "<\\/")
    return f'<html><script type="application/json" data-drupal-selector="drupal-settings-json">{blob}</script></html>'


def test_parse_and_normalise_dashboard_page():
    rows, year = cp.parse_price_page(page())
    assert year == 2026
    d = cp.normalise(rows, year, "May 2026", dt.date(2026, 12, 6))
    by = {i["id"]: i for i in d["instruments"]}
    eu = by["ETS_EU"]
    assert (eu["status"], eu["price"], eu["local_price"], eu["share_covered"]) == ("active", 84.89, "€73", 0.363)
    assert eu["jurisdiction"].startswith("EU countries")  # not "Iceland"
    assert by["Tax_MX_SLP"]["name"] == "San Luis Potosí carbon tax" and by["Tax_MX_SLP"]["country"] == "Mexico"
    assert by["Tax_CA_BC"]["status"] == "ended" and by["Tax_CA_BC"]["last_year"] == 2024
    assert by["ETS_IN"]["status"] == "no_price" and by["ETS_IN"]["local_price"] is None
    assert [i["id"] for i in d["instruments"]][0] == "ETS_EU"  # highest current price first


def test_release_name_from_download_link():
    html = '<a href="/sites/default/files/2026-08/Download_data_May_2026.xlsx">Download Data in Excel</a>'
    release, url = cp.parse_release(html)
    assert release == "May 2026" and url.startswith("https://carbonpricingdashboard.worldbank.org/sites/")


def test_blocked_refresh_keeps_saved_data(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    saved = cp.normalise(cp.parse_price_page(page())[0], 2026, "May 2026", dt.date(2026, 12, 6))
    (tmp_path / cp.DATA_FILE).write_text(json.dumps(saved), encoding="utf-8")

    def blocked(url, timeout=30):
        raise cp.Blocked(f"{url} answered with a bot check")
    monkeypatch.setattr(cp, "fetch", blocked)
    assert cp.refresh(tmp_path) is False
    assert json.loads((tmp_path / cp.DATA_FILE).read_text(encoding="utf-8")) == saved


def test_unchanged_data_keeps_its_updated_date(tmp_path):
    rows, year = cp.parse_price_page(page())
    assert cp.save_if_changed(tmp_path, cp.normalise(rows, year, "May 2026", dt.date(2026, 12, 6)))
    assert not cp.save_if_changed(tmp_path, cp.normalise(rows, year, "May 2026", dt.date(2027, 1, 6)))
    assert cp.load(tmp_path)["updated"] == "2026-12-06"


def test_saved_data_and_page():
    data = cp.load(ROOT)
    assert data and data["instruments"], "data/carbon_prices.json should be in the repo"
    assert all(i["status"] in ("active", "no_price", "ended") for i in data["instruments"])
    html = cp.page_html(data)
    for must in ('aria-current="page">Carbon prices', "Updated <time", 'href="explainers.html#ets"',
                 'href="explainers.html#carbon-tax"', cp.PRICE_PAGE, cp.ABOUT_PAGE, "CC BY 4.0", "not affiliated"):
        assert must in html
    assert "Ã" not in html
    assert "<script src" not in html  # no outside scripts
