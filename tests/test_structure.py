import zipfile
from pathlib import Path

import pytest
from lxml import etree

from md2farsi import convert, convert_text
from md2farsi.ooxml import PPR_ORDER, reorder
from md2farsi.verify import verify_docx

FIXTURE = Path(__file__).parent / "fixtures" / "torture.md"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


@pytest.fixture(scope="module")
def converted(tmp_path_factory):
    out = tmp_path_factory.mktemp("out") / "torture.docx"
    result = convert(FIXTURE, out, options={"embed_fonts": False})
    return result


def test_conversion_ok(converted):
    assert converted.ok
    assert converted.docx_path.stat().st_size > 5000


def test_structure_verification_passes(converted):
    verification = verify_docx(converted.docx_path)
    assert verification.ok, verification.report_text()


def test_section_is_rtl(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        document = etree.fromstring(archive.read("word/document.xml"))
    sect = document.find(".//w:body/w:sectPr", NS)
    assert sect.find("w:bidi", NS) is not None
    assert sect.find("w:pgSz", NS) is not None


def test_table_is_rtl_and_has_header(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        document = etree.fromstring(archive.read("word/document.xml"))
    tables = document.findall(".//w:tbl", NS)
    assert len(tables) == 1
    assert tables[0].find("w:tblPr/w:bidiVisual", NS) is not None
    assert tables[0].find(".//w:trPr/w:tblHeader", NS) is not None


def test_numbering_parts(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        numbering = etree.fromstring(archive.read("word/numbering.xml"))
    abstract = numbering.findall("w:abstractNum", NS)
    assert len(abstract) == 2
    assert abstract[0].find("w:lvl/w:pPr/w:bidi", NS) is not None


def test_paragraph_starting_with_latin_is_bidi(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        document = etree.fromstring(archive.read("word/document.xml"))
    paragraphs = document.findall(".//w:body/w:p", NS)
    target = None
    for paragraph in paragraphs:
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", NS))
        if text.startswith("API"):
            target = paragraph
            break
    assert target is not None, "پاراگراف شروع‌شده با API پیدا نشد"
    ppr = target.find("w:pPr", NS)
    assert ppr.find("w:bidi", NS) is not None


def test_code_paragraph_is_ltr(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        document = etree.fromstring(archive.read("word/document.xml"))
    found = False
    for paragraph in document.findall(".//w:body/w:p", NS):
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", NS))
        if "def greet" in text:
            bidi = paragraph.find("w:pPr/w:bidi", NS)
            assert bidi is not None
            assert bidi.get(f"{{{W}}}val") == "0"
            found = True
    assert found


def test_normalized_numbers_reach_document(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "۱۴۰۲" in xml  # 1402 در مارک‌داون
    assert "v1.2.3" in xml  # نسخه نباید تغییر کند


def test_core_properties(converted):
    with zipfile.ZipFile(converted.docx_path) as archive:
        core = archive.read("docProps/core.xml").decode("utf-8")
    assert "آزمون شکنجهٔ md2farsi" in core


def test_deterministic_output(tmp_path):
    first = tmp_path / "a.docx"
    second = tmp_path / "b.docx"
    convert(FIXTURE, first, options={"embed_fonts": False})
    convert(FIXTURE, second, options={"embed_fonts": False})
    assert first.read_bytes() == second.read_bytes()


def test_empty_markdown(tmp_path):
    target = tmp_path / "empty.docx"
    result = convert_text("", target)
    assert result.ok
    verification = verify_docx(result.docx_path)
    assert verification.ok, verification.report_text()


def test_missing_image_warns(tmp_path):
    source = tmp_path / "doc.md"
    source.write_text("![گمشده](nope.png)\n\nمتن", encoding="utf-8")
    result = convert(source, tmp_path / "out.docx", options={"embed_fonts": False})
    assert result.ok
    assert any("تصویر" in warning for warning in result.warnings)


def test_reorder_fixes_wrong_order():
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    element = parse_xml(
        f'<w:pPr {nsdecls("w")}><w:jc w:val="both"/><w:bidi/><w:spacing w:after="0"/></w:pPr>'
    )
    reorder(element, PPR_ORDER)
    names = [child.tag.split("}")[1] for child in element]
    assert names == ["bidi", "spacing", "jc"]


def test_heading_alignment_is_logical(converted):
    """در پاراگراف bidi مقدار w:jc باید start/end باشد، نه right/left.

    Word در پاراگراف راست‌به‌چپ مقدار right را «انتهای خط» (سمت چپ) می‌فهمد
    و همین باعث می‌شد تیترها چپ‌چین شوند.
    """
    with zipfile.ZipFile(converted.docx_path) as archive:
        document = etree.fromstring(archive.read("word/document.xml"))
    normal = f"{{{W}}}val"
    headings = []
    for paragraph in document.findall(".//w:body/w:p", NS):
        style = paragraph.find("w:pPr/w:pStyle", NS)
        if style is not None and (style.get(normal) or "").startswith("Heading"):
            headings.append(paragraph)
    assert headings
    for paragraph in headings:
        jc = paragraph.find("w:pPr/w:jc", NS)
        assert jc is not None and jc.get(normal) == "start"


def test_table_styles_do_not_repeat_bidi_visual(converted):
    """bidiVisual در استایل و در خود جدول هم‌زمان، جدول را دو بار آینه می‌کند."""
    with zipfile.ZipFile(converted.docx_path) as archive:
        styles = etree.fromstring(archive.read("word/styles.xml"))
    for style in styles.findall("w:style", NS):
        if style.get(f"{{{W}}}type") != "table":
            continue
        assert style.find("w:tblPr/w:bidiVisual", NS) is None
