from pathlib import Path

from radar.explainers import load, page_html, to_html_blocks, write_explainers
from radar.render import site_tabs

ROOT = Path(__file__).resolve().parents[1]


def test_starter_explainers_load_in_order():
    found = load(ROOT / "content/explainers")
    slugs = [e.slug for e in found]
    assert slugs[:10] == ["co2e", "scope-emissions", "climate-disclosure", "eu-reporting", "net-zero", "sbti",
                          "electrification", "ets", "carbon-tax", "cbam"]
    known = set(slugs)
    for e in found:
        assert e.title and e.short and e.body
        assert set(e.related) <= known, f"{e.slug}: unknown related explainer"
        assert all(u.startswith("https://") for _, u in e.sources)
        assert all(":" not in k or v for k, v in e.facts)


def test_markdown_subset_and_escaping():
    html = to_html_blocks("## Head\n\nSome **bold** and *it* <b>x</b> [a](https://e.org) [bad](javascript:alert(1))\n\n"
                          "- one\n- two\n\n1. first\n2. second")
    assert "<h3>Head</h3>" in html and "<strong>bold</strong>" in html and "<em>it</em>" in html
    assert "&lt;b&gt;" in html and 'href="https://e.org"' in html and "javascript:" not in html
    assert "<ul><li>one</li><li>two</li></ul>" in html and "<ol><li>first</li><li>second</li></ol>" in html


def test_page_written_and_tabs_mark_current_page(tmp_path):
    d = tmp_path / "content/explainers"; d.mkdir(parents=True)
    (d / "b.md").write_text("---\ntitle: B\norder: 2\n---\nBody B")
    (d / "a.md").write_text("---\ntitle: A\norder: 1\nrelated: [b, missing]\n---\nBody A")
    (d / "_draft.md").write_text("---\ntitle: Draft\n---\nhidden")
    (d / "notitle.md").write_text("no header")
    html = write_explainers(tmp_path).read_text()
    assert html.index('id="a"') < html.index('id="b"') and "Draft" not in html
    assert '<a href="#b">B</a>' in html and "missing" not in html
    assert 'href="explainers.html" aria-current="page"' in html
    assert 'href="index.html" aria-current' in site_tabs("index.html")
    assert "No explainers yet" in page_html([])


def test_diagrams_and_big_picture_are_inlined():
    from radar.explainers import load_overview
    folder = ROOT / "content/explainers"
    found = load(folder)
    assert all(e.diagram.startswith("<svg") and e.figure for e in found), "every starter guide has a diagram"
    html = page_html(found, load_overview(folder))
    assert html.count('<figure class="ex-fig"><svg class="dg"') == len(found)
    assert html.count('class="step"') == 11 and "<script" not in html
    for e in found:
        assert f'href="#{e.slug}"' in html  # every guide is reachable from the big picture


def test_svg_scripts_are_stripped(tmp_path):
    d = tmp_path / "content/explainers/diagrams"; d.mkdir(parents=True)
    (d.parent / "x.md").write_text("---\ntitle: X\n---\nBody")
    (d / "x.svg").write_text('<?xml version="1.0"?><svg onload="alert(1)"><script>alert(2)</script><rect/></svg>')
    html = write_explainers(tmp_path).read_text()
    assert "alert" not in html and '<svg class="dg"' in html


def test_updated_dates_shown(tmp_path):
    d = tmp_path / "content/explainers"; d.mkdir(parents=True)
    (d / "a.md").write_text("---\ntitle: A\nupdated: 2026-12-05\n---\nBody")
    (d / "b.md").write_text("---\ntitle: B\nupdated: 2027-01-09\n---\nBody")
    (d / "c.md").write_text("---\ntitle: C\nupdated: not a date\n---\nBody")
    html = write_explainers(tmp_path).read_text()
    assert html.count('class="upd"') == 2 and "Updated <time datetime=\"2026-12-05\">5 December 2026</time>" in html
    assert 'Last updated <time datetime="2027-01-09">9 January 2027</time>' in html
    assert all(e.updated for e in load(ROOT / "content/explainers")), "every guide has an updated date"
