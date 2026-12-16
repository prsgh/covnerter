"""???? numbering.xml ??????????."""
from __future__ import annotations

from ..ooxml import half_points
from ..theme import Profile
from ._common import W_NS, XML_HEAD


def build_numbering(profile: Profile) -> str:
    """numbering.xml با یک abstractNum بولت و یک abstractNum عددی، هر دو RTL."""
    persian = profile.persian_font
    latin = profile.latin_font
    size = half_points(profile.body_size)
    lvl_rpr = (
        f'<w:rPr><w:rFonts w:ascii="{latin}" w:hAnsi="{latin}" w:cs="{persian}"/>'
        f'<w:rtl/><w:szCs w:val="{size}"/>'
        '<w:lang w:val="fa-IR" w:bidi="fa-IR"/></w:rPr>'
    )

    def level(index: int, fmt: str, text: str, *, font: str | None = None, char: str = "") -> str:
        left = 360 + index * 360
        if fmt == "bullet":
            ppr = (
                f'<w:pPr><w:bidi/><w:ind w:right="{left}" w:left="{left}" w:hanging="240"/>'
                '<w:jc w:val="both"/></w:pPr>'
            )
        else:
            ppr = (
                f'<w:pPr><w:bidi/><w:ind w:right="{left}" w:left="{left}" w:hanging="300"/>'
                '<w:jc w:val="both"/></w:pPr>'
            )
        font_xml = ""
        if fmt == "bullet":
            font_xml = '<w:rFonts w:ascii="Segoe UI Symbol" w:hAnsi="Segoe UI Symbol" w:cs="Segoe UI Symbol"/>'
        return (
            f'<w:lvl w:ilvl="{index}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>'
            f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="right"/>{ppr}'
            f'<w:rPr>{font_xml}{lvl_rpr}</w:rPr></w:lvl>'
        )

    bullets = ["•", "◦", "▪"] * 3
    abstract_bullet = (
        '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
        + "".join(level(i, "bullet", bullets[i] if i < len(bullets) else "•") for i in range(9))
        + "</w:abstractNum>"
    )

    decimal_texts = ["%1.", "%2.", "%3.", "%4.", "%5.", "%6.", "%7.", "%8.", "%9."]
    abstract_number = (
        '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
        + "".join(level(i, "decimal", decimal_texts[i]) for i in range(9))
        + "</w:abstractNum>"
    )

    return (
        XML_HEAD
        + f"<w:numbering {W_NS}>"
        + abstract_bullet
        + abstract_number
        + '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        + '<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
        + "</w:numbering>"
    )
