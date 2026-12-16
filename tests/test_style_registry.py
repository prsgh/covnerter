from __future__ import annotations

from lxml import etree

from md2farsi import style_registry as registry
from md2farsi.stylesheet import build_numbering, build_styles
from md2farsi.theme import load_profile

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def test_registry_is_consistent():
    ids = [spec.style_id for spec in registry.STYLES]
    assert len(ids) == len(set(ids))
    assert set(registry.STYLE_BY_ID) == set(ids)
    assert set(registry.ROLE_LABELS) == set(registry.FONT_ROLES)
    for spec in registry.STYLES:
        assert spec.font_role in registry.FONT_ROLES
        if spec.kind == "paragraph":
            assert spec.rtl in (True, False)
        else:
            assert spec.rtl is None


def test_generated_styles_match_registry():
    styles = etree.fromstring(build_styles(load_profile("default")).encode("utf-8"))
    generated = {style.get(f"{{{W}}}styleId") for style in styles.findall("w:style", NS)}
    assert generated == set(registry.STYLE_BY_ID)


def test_numbering_ids_match_registry():
    numbering = etree.fromstring(build_numbering(load_profile("default")).encode("utf-8"))
    nums = {num.get(f"{{{W}}}numId") for num in numbering.findall("w:num", NS)}
    assert nums == set(registry.NUMBERING_IDS)


def test_role_for_style_is_backward_compatible():
    assert registry.role_for_style("Heading2") == "h2"
    assert registry.role_for_style("TableText") == "table"
    assert registry.role_for_style("ListBullet") == "list"
    assert registry.role_for_style("Code") == "code"
    assert registry.role_for_style("BodyText") == "body"
    assert registry.role_for_style("UnknownStyle") == "body"
