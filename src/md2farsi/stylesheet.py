"""ساخت styles.xml، numbering.xml و settings.xml از پروفایل."""

from __future__ import annotations

from .ooxml import color_hex, half_points, twips_cm, twips_points
from .theme import Profile

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _font_rpr(profile: Profile, role: str = "body") -> str:
    """فونت‌های یک نقش: لاتین برای ascii، فونت نقش برای متن فارسی (cs)."""
    cs = profile.style_font(role)
    latin = profile.latin_font if role != "code" else cs
    return (
        f'<w:rFonts w:ascii="{latin}" w:hAnsi="{latin}" w:cs="{cs}" '
        f'w:eastAsia="{latin}"/>'
        f'<w:rtl/><w:lang w:val="en-US" w:bidi="fa-IR"/>'
    )


def build_styles(profile: Profile) -> str:
    persian = profile.style_font("body")
    latin = profile.latin_font
    size = half_points(profile.body_size)
    line = int(round(profile.line_spacing * 240))
    space_after = twips_points(float(profile.get("paragraph.space_after", 6)))
    space_before = twips_points(float(profile.get("paragraph.space_before", 0)))
    align = profile.get("paragraph.align", "justify")
    jc = {"justify": "both", "right": "right", "left": "left"}.get(align, "both")
    overflow = "<w:overflowPunct/>" if profile.get("paragraph.overflow_punct", True) else ""
    first_line = twips_cm(float(profile.get("paragraph.first_line_indent", 0.0)))
    first_line_tag = f'<w:ind w:firstLine="{first_line}"/>' if first_line else ""

    doc_rpr = (
        f'<w:rFonts w:ascii="{latin}" w:hAnsi="{latin}" w:cs="{persian}" w:eastAsia="{latin}"/>'
        f"<w:sz w:val=\"{size}\"/><w:szCs w:val=\"{size}\"/>"
        '<w:rtl/><w:lang w:val="en-US" w:bidi="fa-IR"/>'
    )
    doc_ppr = (
        f'<w:bidi/><w:spacing w:after="{space_after}" w:line="{line}" w:lineRule="auto"/>'
        f'<w:jc w:val="{jc}"/>'
    )

    styles: list[str] = []

    def style(
        style_id: str,
        name: str,
        *,
        kind: str = "paragraph",
        based_on: str | None = "Normal",
        next_style: str | None = None,
        ppr: str = "",
        rpr: str = "",
        default: bool = False,
        qformat: bool = True,
        extra: str = "",
    ) -> None:
        attrs = f'w:type="{kind}" w:styleId="{style_id}"'
        if default:
            attrs += ' w:default="1"'
        parts = [f"<w:style {attrs}><w:name w:val=\"{name}\"/>"]
        if based_on:
            parts.append(f'<w:basedOn w:val="{based_on}"/>')
        if next_style:
            parts.append(f'<w:next w:val="{next_style}"/>')
        parts.append('<w:uiPriority w:val="9"/>')
        if qformat:
            parts.append("<w:qFormat/>")
        if ppr:
            parts.append(f"<w:pPr>{ppr}</w:pPr>")
        if rpr:
            parts.append(f"<w:rPr>{rpr}</w:rPr>")
        parts.append(extra)
        parts.append("</w:style>")
        styles.append("".join(parts))

    # Normal — پاراگراف پایهٔ فارسی
    style(
        "Normal",
        "Normal",
        default=True,
        based_on=None,
        ppr=f'<w:bidi/>{overflow}',
        rpr=f"<w:rFonts w:ascii=\"{latin}\" w:hAnsi=\"{latin}\" w:cs=\"{persian}\"/>"
        f'<w:rtl/><w:lang w:val="en-US" w:bidi="fa-IR"/>',
    )

    # Body Text
    style(
        "BodyText",
        "Body Text",
        ppr=f'<w:bidi/><w:spacing w:before="{space_before}" w:after="{space_after}" '
        f'w:line="{line}" w:lineRule="auto"/>{first_line_tag}<w:jc w:val="{jc}"/>',
        rpr=f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/><w:rtl/>',
        next_style="BodyText",
    )

    # Title / Subtitle
    title_size = half_points(profile.body_size + 10)
    style(
        "Title",
        "Title",
        ppr='<w:bidi/><w:spacing w:before="0" w:after="120" w:line="276" w:lineRule="auto"/>'
        '<w:contextualSpacing/><w:jc w:val="center"/>',
        rpr=f'<w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="{title_size}"/>'
        f'<w:szCs w:val="{title_size}"/><w:rtl/>',
    )
    subtitle_size = half_points(profile.body_size + 3)
    style(
        "Subtitle",
        "Subtitle",
        ppr='<w:bidi/><w:spacing w:before="0" w:after="240"/><w:contextualSpacing/>'
        '<w:jc w:val="center"/>',
        rpr=f'<w:color w:val="595959"/><w:sz w:val="{subtitle_size}"/>'
        f'<w:szCs w:val="{subtitle_size}"/><w:rtl/>',
    )

    # Heading 1..6
    for level in range(1, 7):
        config = profile.heading(level)
        hsize = half_points(float(config.get("size", 14)))
        bold = "<w:b/><w:bCs/>" if config.get("bold", True) else ""
        color = color_hex(config.get("color"), "1F3864")
        before = twips_points(float(config.get("before", 12)))
        after = twips_points(float(config.get("after", 6)))
        style(
            f"Heading{level}",
            f"heading {level}",
            ppr=f'<w:keepNext/><w:keepLines/><w:bidi/>'
            f'<w:spacing w:before="{before}" w:after="{after}" w:line="276" w:lineRule="auto"/>'
            f'<w:jc w:val="start"/><w:outlineLvl w:val="{level - 1}"/>',
            rpr=f"{_font_rpr(profile, f'h{level}')}{bold}"
            f'<w:color w:val="{color}"/><w:sz w:val="{hsize}"/>'
            f'<w:szCs w:val="{hsize}"/>',
            next_style="BodyText",
        )

    # Quote
    quote_size = half_points(profile.body_size)
    style(
        "Quote",
        "Quote",
        ppr='<w:bidi/><w:pBdr><w:right w:val="single" w:sz="18" w:space="8" w:color="B4C6E7"/></w:pBdr>'
        '<w:spacing w:before="80" w:after="80" w:line="312" w:lineRule="auto"/>'
        '<w:ind w:right="284" w:left="284"/><w:jc w:val="both"/>',
        rpr=f'{_font_rpr(profile, "quote")}<w:i w:val="0"/><w:iCs w:val="0"/>'
        f'<w:color w:val="404040"/><w:sz w:val="{quote_size}"/><w:szCs w:val="{quote_size}"/>',
    )

    # Code (LTR)
    code_font = profile.mono_font
    code_size = half_points(max(8.0, profile.body_size - 1.5))
    style(
        "Code",
        "Code",
        ppr='<w:keepLines/><w:bidi w:val="0"/><w:shd w:val="clear" w:color="auto" w:fill="'
        + color_hex(profile.get("code.fill"), "F4F5F7")
        + '"/><w:spacing w:before="80" w:after="120" w:line="240" w:lineRule="auto"/>'
        '<w:ind w:left="170" w:right="170"/><w:jc w:val="left"/>',
        rpr=f'<w:rFonts w:ascii="{code_font}" w:hAnsi="{code_font}" w:cs="{code_font}"/>'
        f'<w:noProof/><w:sz w:val="{code_size}"/><w:szCs w:val="{code_size}"/>'
        '<w:rtl w:val="0"/>',
        qformat=False,
    )

    # Code داخل متن (کاراکتر)
    style(
        "CodeChar",
        "Code Char",
        kind="character",
        based_on=None,
        rpr=f'<w:rFonts w:ascii="{code_font}" w:hAnsi="{code_font}" w:cs="{code_font}"/>'
        f'<w:noProof/><w:sz w:val="{code_size}"/><w:szCs w:val="{code_size}"/>'
        '<w:rtl w:val="0"/>'
        '<w:shd w:val="clear" w:color="auto" w:fill="'
        + color_hex(profile.get("code.fill"), "F4F5F7")
        + '"/>',
        qformat=False,
    )

    # List paragraphs
    style(
        "ListParagraph",
        "List Paragraph",
        ppr='<w:bidi/><w:spacing w:after="60"/><w:contextualSpacing/><w:ind w:right="360" w:left="360"/>',
        rpr=_font_rpr(profile, "list"),
    )
    style(
        "ListBullet",
        "List Bullet",
        ppr='<w:bidi/><w:contextualSpacing/><w:ind w:right="360" w:left="360"/>'
        '<w:jc w:val="both"/>',
        rpr=_font_rpr(profile, "list"),
        next_style="ListBullet",
    )
    style(
        "ListNumber",
        "List Number",
        ppr='<w:bidi/><w:contextualSpacing/><w:ind w:right="360" w:left="360"/>'
        '<w:jc w:val="both"/>',
        rpr=_font_rpr(profile, "list"),
        next_style="ListNumber",
    )

    # متن داخل جدول
    style(
        "TableText",
        "Table Text",
        ppr='<w:bidi/><w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
        '<w:jc w:val="start"/>',
        rpr=_font_rpr(profile, "table"),
        next_style="TableText",
        qformat=False,
    )

    # Caption (شرح شکل / جدول)
    caption_size = half_points(max(8.0, profile.body_size - 1.5))
    style(
        "Caption",
        "caption",
        ppr='<w:bidi/><w:spacing w:before="40" w:after="160"/><w:jc w:val="center"/>',
        rpr=f'{_font_rpr(profile, "caption")}<w:i w:val="0"/><w:iCs w:val="0"/>'
        f'<w:color w:val="595959"/><w:sz w:val="{caption_size}"/>'
        f'<w:szCs w:val="{caption_size}"/>',
        qformat=False,
    )

    # Hyperlink (character)
    style(
        "Hyperlink",
        "Hyperlink",
        kind="character",
        ppr="",
        rpr='<w:color w:val="0563C1"/><w:u w:val="single"/>',
        qformat=False,
    )

    # Header/Footer
    style(
        "Header",
        "header",
        ppr='<w:bidi/><w:jc w:val="center"/>',
        rpr=_font_rpr(profile, "header"),
        qformat=False,
    )
    style(
        "Footer",
        "footer",
        ppr='<w:bidi/><w:jc w:val="center"/>',
        rpr=_font_rpr(profile, "footer"),
        qformat=False,
    )

    # Table style
    border_color = color_hex(profile.get("table.border_color"), "A6B4C8")
    header_fill = color_hex(profile.get("table.header_fill"), "E8EEF7")
    styles.append(
        '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/>'
        '<w:basedOn w:val="TableNormal"/><w:uiPriority w:val="39"/>'
        "<w:pPr><w:bidi/><w:spacing w:before=\"20\" w:after=\"20\" w:line=\"240\" "
        "w:lineRule=\"auto\"/><w:jc w:val=\"start\"/></w:pPr>"
        "<w:tblPr><w:tblBorders>"
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        "</w:tblBorders><w:tblCellMar>"
        '<w:top w:w="60" w:type="dxa"/><w:left w:w="100" w:type="dxa"/>'
        '<w:bottom w:w="60" w:type="dxa"/><w:right w:w="100" w:type="dxa"/>'
        "</w:tblCellMar></w:tblPr>"
        "<w:tblStylePr w:type=\"firstRow\"><w:rPr><w:b/><w:bCs/></w:rPr>"
        f'<w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="{header_fill}"/></w:tcPr>'
        "</w:tblStylePr>"
        "</w:style>"
    )
    styles.append(
        '<w:style w:type="table" w:default="1" w:styleId="TableNormal">'
        '<w:name w:val="Normal Table"/><w:uiPriority w:val="99"/>'
        "<w:semiHidden/><w:unhideWhenUsed/>"
        "<w:tblPr><w:tblInd w:w=\"0\" w:type=\"dxa\"/><w:tblCellMar>"
        '<w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/>'
        '<w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/>'
        "</w:tblCellMar></w:tblPr></w:style>"
    )

    return (
        XML_HEAD
        + f"<w:styles {W_NS}>"
        + "<w:docDefaults>"
        + f"<w:rPrDefault><w:rPr>{doc_rpr}</w:rPr></w:rPrDefault>"
        + f"<w:pPrDefault><w:pPr>{doc_ppr}</w:pPr></w:pPrDefault>"
        + "</w:docDefaults>"
        + "".join(styles)
        + "</w:styles>"
    )


def role_for_style(style_id: str) -> str:
    """نقش فونت یک استایل از styleId آن (برای اسناد مرجع)."""
    sid = (style_id or "").strip().lower()
    if sid in ("code", "sourcecode", "htmlpreformatted"):
        return "code"
    if sid.startswith("heading"):
        level = sid[len("heading"):]
        if level.isdigit() and 1 <= int(level) <= 6:
            return f"h{int(level)}"
        return "heading"
    mapping = {
        "title": "title",
        "subtitle": "subtitle",
        "quote": "quote",
        "caption": "caption",
        "header": "header",
        "footer": "footer",
        "tabletext": "table",
    }
    if sid in mapping:
        return mapping[sid]
    if sid.startswith("list"):
        return "list"
    return "body"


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


def patch_styles_rtl(raw: bytes, profile: Profile) -> bytes:
    """استایل‌های سند مرجع کاربر را می‌گیرد و RTL را در آن‌ها تضمین می‌کند.

    استایل‌های لازم که در سند مرجع نبودند از استایل تولیدی افزوده می‌شوند.
    """
    from lxml import etree

    from .ooxml import PPR_ORDER, RPR_ORDER, reorder

    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ns = {}

    def w(tag: str) -> str:
        return f"{{{W}}}{tag}"

    generated = etree.fromstring(build_styles(profile).encode("utf-8"))
    try:
        user = etree.fromstring(raw) if raw else None
    except etree.XMLSyntaxError:
        user = None
    if user is None:
        return etree.tostring(generated, xml_declaration=True, encoding="UTF-8", standalone=True)

    def sub(parent, tag: str):
        if parent is None:
            return None
        return parent.find(w(tag))

    def ensure(parent, tag: str, attrs: dict[str, str] | None = None):
        element = sub(parent, tag)
        if element is None:
            element = etree.SubElement(parent, w(tag))
        for key, value in (attrs or {}).items():
            element.set(w(key), value)
        return element

    latin = profile.latin_font
    body_half = half_points(profile.body_size)

    # docDefaults
    defaults = sub(user, "docDefaults")
    if defaults is None:
        defaults = etree.SubElement(user, w("docDefaults"))
        user.remove(defaults)
        user.insert(0, defaults)
    rpr_default = sub(defaults, "rPrDefault")
    if rpr_default is None:
        rpr_default = etree.SubElement(defaults, w("rPrDefault"))
    rpr = sub(rpr_default, "rPr")
    if rpr is None:
        rpr = etree.SubElement(rpr_default, w("rPr"))
    fonts_el = ensure(rpr, "rFonts")
    fonts_el.set(w("cs"), profile.style_font("body"))
    fonts_el.set(w("ascii"), latin)
    fonts_el.set(w("hAnsi"), latin)
    ensure(rpr, "rtl")
    ensure(rpr, "lang", {"val": "en-US", "bidi": "fa-IR"})
    ensure(rpr, "szCs", {"val": str(body_half)})
    reorder(rpr, RPR_ORDER)
    ppr_default = sub(defaults, "pPrDefault")
    if ppr_default is None:
        ppr_default = etree.SubElement(defaults, w("pPrDefault"))
    ppr = sub(ppr_default, "pPr")
    if ppr is None:
        ppr = etree.SubElement(ppr_default, w("pPr"))
    ensure(ppr, "bidi")
    ensure(ppr, "jc", {"val": "both"})
    reorder(ppr, PPR_ORDER)

    # استایل‌های موجود
    existing_ids = set()
    for style in user.findall(w("style")):
        style_id = style.get(w("styleId")) or ""
        existing_ids.add(style_id)
        kind = style.get(w("type")) or "paragraph"
        if kind == "table":
            # bidiVisual روی خود جدول نوشته می‌شود؛ اگر در استایل هم باشد
            # Word جدول را دو بار آینه می‌کند و باز چپ‌به‌راست می‌شود.
            tbl_pr = sub(style, "tblPr")
            existing = sub(tbl_pr, "bidiVisual")
            if existing is not None:
                tbl_pr.remove(existing)
            continue
        if kind not in ("paragraph", "character"):
            continue
        is_code = style_id.lower() in ("code", "sourcecode", "htmlpreformatted")
        if kind == "paragraph":
            p = sub(style, "pPr")
            if p is None:
                p = etree.SubElement(style, w("pPr"))
            bidi = sub(p, "bidi")
            if is_code:
                if bidi is None:
                    bidi = etree.SubElement(p, w("bidi"))
                bidi.set(w("val"), "0")
            else:
                ensure(p, "bidi")
            reorder(p, PPR_ORDER)
        r = sub(style, "rPr")
        if r is None:
            r = etree.SubElement(style, w("rPr"))
        role_font = profile.style_font(role_for_style(style_id))
        fonts_el = ensure(r, "rFonts")
        fonts_el.set(w("cs"), role_font)
        if is_code:
            fonts_el.set(w("ascii"), role_font)
            fonts_el.set(w("hAnsi"), role_font)
        ensure(r, "szCs", {"val": str(body_half)})
        rtl_el = sub(r, "rtl")
        if rtl_el is None:
            rtl_el = etree.SubElement(r, w("rtl"))
        if is_code:
            rtl_el.set(w("val"), "0")
        ensure(r, "lang", {"val": "en-US", "bidi": "fa-IR"})
        reorder(r, RPR_ORDER)

    # استایل‌های ضروریِ جامانده
    for style in generated.findall(w("style")):
        style_id = style.get(w("styleId")) or ""
        if style_id in existing_ids:
            continue
        user.append(style)

    return etree.tostring(user, xml_declaration=True, encoding="UTF-8", standalone=True)


def build_settings(profile: Profile, *, embed_fonts: bool, update_fields: bool) -> str:
    parts = [
        '<w:zoom w:percent="100"/>',
        '<w:proofState w:spelling="clean" w:grammar="clean"/>',
        '<w:defaultTabStop w:val="720"/>',
        "<w:characterSpacingControl w:val=\"doNotCompress\"/>",
    ]
    if update_fields:
        parts.append('<w:updateFields w:val="true"/>')
    if embed_fonts:
        parts.append("<w:embedTrueTypeFonts/>")
        parts.append("<w:saveSubsetFonts/>")
    parts.append(
        '<w:compat><w:compatSetting w:name="compatibilityMode" '
        'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
    )
    parts.append('<w:themeFontLang w:val="en-US" w:bidi="fa-IR"/>')
    parts.append(
        '<w:clrSchemeMapping w:bg1="light1" w:t1="dark1" w:bg2="light2" w:t2="dark2" '
        'w:accent1="accent1" w:accent2="accent2" w:accent3="accent3" w:accent4="accent4" '
        'w:accent5="accent5" w:accent6="accent6" w:hyperlink="hyperlink" '
        'w:followedHyperlink="followedHyperlink"/>'
    )
    return XML_HEAD + f"<w:settings {W_NS}>{''.join(parts)}</w:settings>"
