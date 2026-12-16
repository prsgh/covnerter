"""????? RTL ??? styles.xml ??? ???? ?????."""
from __future__ import annotations

from ..ooxml import PPR_ORDER, RPR_ORDER, half_points, reorder
from ..theme import Profile
from .styles import build_styles, role_for_style


def patch_styles_rtl(raw: bytes, profile: Profile) -> bytes:
    """استایل‌های سند مرجع کاربر را می‌گیرد و RTL را در آن‌ها تضمین می‌کند.

    استایل‌های لازم که در سند مرجع نبودند از استایل تولیدی افزوده می‌شوند.
    """
    from lxml import etree

    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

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
