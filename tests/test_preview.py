from __future__ import annotations

from md2farsi import ir
from md2farsi.md_parse import parse_markdown
from md2farsi.preview import render_html


def test_preview_renders_blocks():
    document = parse_markdown("# عنوان\n\nمتن **پررنگ** و `کد`.\n\n- یک\n- دو")
    output = render_html(document)
    assert "<h1>عنوان</h1>" in output
    assert "<strong>پررنگ</strong>" in output
    assert "<code>کد</code>" in output
    assert "<ul><li>یک</li><li>دو</li></ul>" in output


def test_preview_escapes_html_and_unsafe_links():
    document = parse_markdown("متن <script>alert(1)</script>\n\n[بد](javascript:alert(1))")
    output = render_html(document)
    assert "<script>" not in output
    assert 'href="javascript:' not in output

    from md2farsi.preview import _safe_href

    assert _safe_href("javascript:alert(1)") == "#"
    assert _safe_href("java\nscript:alert(1)") == "#"
    assert _safe_href("https://example.com/a?b=1") == "https://example.com/a?b=1"


def test_preview_blocks_raw_html_cannot_be_injected():
    document = parse_markdown('<img src=x onerror="alert(1)">\n\nمتن')
    output = render_html(document)
    assert "onerror" not in output or "&lt;" in output
    assert "<img" not in output


def test_iter_blocks_walks_nested_structures():
    document = parse_markdown("> - یک\n>   - دو\n\nپاراگراف")
    names = [type(block).__name__ for block in ir.iter_blocks(document.blocks)]
    assert names.count("ListBlock") == 2
    assert names.count("Paragraph") >= 1
    assert "Quote" in names
