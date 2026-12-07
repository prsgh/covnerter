from md2farsi import ir
from md2farsi.md_parse import parse_markdown


def kinds(document):
    return [type(block).__name__ for block in document.blocks]


def test_headings_and_paragraphs():
    document = parse_markdown("# تیتر\n\nمتن ساده\n\n## زیرتیتر")
    assert kinds(document) == ["Heading", "Paragraph", "Heading"]
    assert document.blocks[0].level == 1
    assert document.blocks[2].level == 2


def test_front_matter():
    text = "---\ntitle: عنوان\nauthor: نویسنده\n---\n\nمتن\n"
    document = parse_markdown(text)
    assert document.title == "عنوان"
    assert document.author == "نویسنده"
    assert kinds(document) == ["Paragraph"]


def test_title_falls_back_to_first_heading():
    document = parse_markdown("# عنوان اصلی\n\nمتن")
    assert document.title == "عنوان اصلی"


def test_inline_formatting():
    document = parse_markdown("متن **بولد** و *ایتالیک* و `code`.")
    paragraph = document.blocks[0]
    assert any(inline.bold for inline in paragraph.inlines)
    assert any(inline.italic for inline in paragraph.inlines)
    assert any(inline.kind == "code" for inline in paragraph.inlines)


def test_link_inline():
    document = parse_markdown("[متن](https://example.com)")
    link = document.blocks[0].inlines[0]
    assert link.link == "https://example.com"
    assert link.text == "متن"


def test_nested_list():
    document = parse_markdown("- یک\n  - دو\n- سه")
    block = document.blocks[0]
    assert isinstance(block, ir.ListBlock)
    assert len(block.items) == 2
    nested = [sub for sub in block.items[0] if isinstance(sub, ir.ListBlock)]
    assert nested and len(nested[0].items) == 1


def test_ordered_list_start():
    document = parse_markdown("3. سه\n4. چهار")
    block = document.blocks[0]
    assert block.ordered and block.start == 3


def test_table_with_alignment():
    text = "| راست | وسط | چپ |\n| ---: | :--: | :-- |\n| یک | دو | سه |"
    document = parse_markdown(text)
    table = document.blocks[0]
    assert isinstance(table, ir.Table)
    assert table.aligns[:3] == ["right", "center", "left"]
    assert len(table.header) == 3
    assert ir.inline_plain_text(table.rows[0][0]) == "یک"


def test_code_block():
    document = parse_markdown("```python\nprint('x')\n```")
    block = document.blocks[0]
    assert isinstance(block, ir.CodeBlock)
    assert block.lang == "python"
    assert "print" in block.text


def test_quote_inside():
    document = parse_markdown("> نقل قول\n> دوم")
    quote = document.blocks[0]
    assert isinstance(quote, ir.Quote)
    assert ir.inline_plain_text(quote.blocks[0].inlines).startswith("نقل")


def test_image_becomes_block():
    document = parse_markdown("![شرح](pic.png)")
    assert isinstance(document.blocks[0], ir.ImageBlock)
    assert document.blocks[0].src == "pic.png"


def test_footnotes_collected():
    document = parse_markdown("متن[^1]\n\n[^1]: یادداشت")
    assert document.footnotes
    assert document.footnotes[0][0] == "1"
    assert isinstance(document.blocks[-1], ir.Footnotes)


def test_empty_input():
    document = parse_markdown("")
    assert document.blocks == []


def test_html_tags_are_stripped():
    document = parse_markdown("<div>سلام</div>\n\nمتن <b>بولد</b>")
    assert "b" not in ir.inline_plain_text(document.blocks[0].inlines)
    assert "سلام" in ir.inline_plain_text(document.blocks[0].inlines)
