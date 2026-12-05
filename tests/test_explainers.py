from pathlib import Path

from radar.explainers import load, page_html, to_html_blocks, write_explainers
from radar.render import site_tabs

ROOT = Path(__file__).resolve().parents[1]


def test_starter_explainers_load_in_order():
    found = load(ROOT / "content/explainers")
    slugs = [e.slug for e in found]
    assert slugs[:5] == ["ets", "carbon-tax", "cbam", "scope-emissions", "carbon-offsets"]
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
