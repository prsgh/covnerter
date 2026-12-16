"""پایهٔ سازندهٔ Word: صفحه، ابزارهای XML، run و مسیر دارایی‌ها."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from docx import Document as DocxDocument
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

from .. import ir
from ..diagnostics import WarningCode, WarningItem
from ..normalize import normalize_text
from ..ooxml import (
    PPR_ORDER,
    RPR_ORDER,
    SECTPR_ORDER,
    color_hex,
    esc,
    half_points,
    reorder,
    twips_cm,
)
from ..theme import Profile

NSDECL = nsdecls("w", "r")
RT_HYPERLINK = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"

PAGE_SIZES = {"A4": (11906, 16838), "A5": (8391, 11906), "Letter": (12240, 15840)}


def jc_value(align: str, *, bidi: bool = True) -> str:
    """مقدار ``w:jc`` را از «سمت دیداری» به «سمت منطقی» Word تبدیل می‌کند.

    در پاراگراف دوطرفه (``w:bidi``)، Word مقدارهای left/right را منطقی
    (start/end) تفسیر می‌کند: ``right`` یعنی «انتهای خط»، که در پاراگراف
    راست‌به‌چپ همان سمت چپ است. پس برای گرفتن سمت بینایی درست، از
    ``start``/``end`` استفاده می‌کنیم که جهت‌آگاه‌اند.
    """
    if not bidi:
        return align
    return {"right": "start", "left": "end"}.get(align, align)


class BuildError(RuntimeError):
    pass


class DocBuilderBase:
    def __init__(
        self,
        profile: Profile,
        *,
        base_dir: Path | None = None,
        options: dict[str, Any] | None = None,
        base_document: Any = None,
    ):
        self.profile = profile
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        self.options = options or {}
        self.warnings: list[str] = []
        self.warning_items: list[WarningItem] = []
        self.norm_counts: dict[str, int] = {}
        self.norm_samples: list[str] = []
        self.reference = base_document is not None
        if base_document is not None:
            self.doc = base_document
            self._clear_body()
        else:
            self.doc = DocxDocument()
        self._digits = self.options.get("digits") or profile.get("normalize.digits", "persian")
        self._zwnj = self.options.get("zwnj") or profile.get("normalize.zwnj", "safe")
        self._canonical = bool(profile.get("normalize.canonical", True))
        self._quotes = profile.get("normalize.quotes", "guillemets")
        self._footnote_numbers: dict[str, int] = {}
        self._footnote_order: list[str] = []
        self._setup_page()

    if TYPE_CHECKING:
        # امضای متدهایی که میکسین‌های دیگر در زمان اجرا فراهم می‌کنند.
        def _paragraph(
            self,
            *,
            style: str = "BodyText",
            align: str | None = None,
            quote: bool = False,
            indent: int = 0,
            keep_next: bool = False,
            numbering: tuple[int, int] | None = None,
            page_break_before: bool = False,
            bidi: bool = True,
        ) -> Any: ...
        def _render_heading(self, block: ir.Heading) -> None: ...
        def _render_table(self, block: ir.Table) -> None: ...
        def _render_blocks(self, blocks: list[ir.Block], *, indent: int = 0, quote: bool = False) -> None: ...

    # ------------------------------------------------------------- page
    def _clear_body(self) -> None:
        body = self.doc.element.body
        for child in list(body):
            if child.tag != qn("w:sectPr"):
                body.remove(child)

    def _setup_page(self) -> None:
        section = self.doc.sections[0]
        sect_pr = section._sectPr
        if self.reference:
            # استایل و صفحهٔ کاربر حفظ می‌شود؛ فقط جهت صفحه تضمین می‌شود
            if sect_pr.find(qn("w:bidi")) is None:
                sect_pr.append(parse_xml(f"<w:bidi {NSDECL}/>"))
                reorder(sect_pr, SECTPR_ORDER)
            try:
                width = int(section.page_width.twips) if section.page_width else 11906
                left = int(section.left_margin.twips) if section.left_margin else 1417
                right = int(section.right_margin.twips) if section.right_margin else 1417
                self.text_width = width - left - right
            except (AttributeError, TypeError):
                self.text_width = 9070
            return
        width, height = PAGE_SIZES.get(str(self.profile.get("page.size", "A4")), PAGE_SIZES["A4"])
        margins = [float(v) for v in self.profile.get("page.margins_cm", [2.5] * 4)]
        top, right, bottom, left = (twips_cm(value) for value in margins)

        for tag in ("w:pgSz", "w:pgMar", "w:bidi", "w:cols", "w:docGrid"):
            existing = sect_pr.find(qn(tag))
            if existing is not None:
                sect_pr.remove(existing)

        sect_pr.append(
            parse_xml(
                f'<w:pgSz {NSDECL} w:w="{width}" w:h="{height}"/>'
            )
        )
        sect_pr.append(
            parse_xml(
                f'<w:pgMar {NSDECL} w:top="{top}" w:right="{right}" w:bottom="{bottom}" '
                f'w:left="{left}" w:header="708" w:footer="708" w:gutter="0"/>'
            )
        )
        sect_pr.append(parse_xml(f'<w:cols {NSDECL} w:space="708"/>'))
        sect_pr.append(parse_xml(f'<w:bidi {NSDECL}/>'))
        reorder(sect_pr, SECTPR_ORDER)

        self.text_width = width - right - left
        self._setup_footer(section)

    def _setup_footer(self, section) -> None:
        footer = section.footer
        paragraph = footer.paragraphs[0]
        self._set_ppr(paragraph, '<w:pStyle w:val="Footer"/><w:bidi/><w:jc w:val="center"/>')
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:rPr><w:sz w:val="18"/><w:szCs w:val="18"/><w:rtl/></w:rPr>'
                '<w:fldChar w:fldCharType="begin"/></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:rPr><w:rtl/></w:rPr>'
                '<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:rPr><w:rtl/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:rPr><w:rtl/></w:rPr><w:t>1</w:t></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:rPr><w:rtl/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>'
            )
        )

    # --------------------------------------------------------- xml utils
    def _set_ppr(self, paragraph, inner: str) -> None:
        element = parse_xml(f"<w:pPr {NSDECL}>{inner}</w:pPr>")
        reorder(element, PPR_ORDER)
        existing = paragraph._p.find(qn("w:pPr"))
        if existing is not None:
            paragraph._p.replace(existing, element)
        else:
            paragraph._p.insert(0, element)

    def _new_paragraph(self, inner_ppr: str) -> Any:
        paragraph = self.doc.add_paragraph()
        self._set_ppr(paragraph, inner_ppr)
        return paragraph

    def _rpr(
        self,
        *,
        rtl: bool,
        bold: bool = False,
        italic: bool = False,
        mono: bool = False,
        code_shade: bool = False,
        color: str | None = None,
        size: float | None = None,
        superscript: bool = False,
        link: bool = False,
        strike: bool = False,
        lang_bidi: bool = True,
    ):
        """فرمت مستقیم یک run.

        عمداً هیچ ``w:rFonts`` نمی‌نویسیم: فونت از استایل می‌آید. اگر روی run
        فونت بنویسیم، تغییر فونت استایل در Word هیچ اثری ندارد.
        """
        parts: list[str] = []
        if link:
            parts.append('<w:rStyle w:val="Hyperlink"/>')
        elif mono:
            parts.append('<w:rStyle w:val="CodeChar"/>')
        if bold:
            parts.append("<w:b/><w:bCs/>")
        if italic:
            parts.append("<w:i/><w:iCs/>")
        if strike:
            parts.append("<w:strike/>")
        if code_shade:
            parts.append(
                '<w:shd w:val="clear" w:color="auto" w:fill="'
                + color_hex(self.profile.get("code.fill"), "F1F2F4")
                + '"/>'
            )
        if color:
            parts.append(f'<w:color w:val="{color_hex(color)}"/>')
        if size is not None:
            half = half_points(size)
            parts.append(f'<w:sz w:val="{half}"/><w:szCs w:val="{half}"/>')
        if link:
            parts.append('<w:u w:val="single"/>')
        if superscript:
            parts.append('<w:vertAlign w:val="superscript"/>')
        if rtl:
            parts.append("<w:rtl/>")
        else:
            parts.append('<w:rtl w:val="0"/>')
        if lang_bidi:
            parts.append('<w:lang w:val="en-US" w:bidi="fa-IR"/>')
        inner = "".join(parts)
        element = parse_xml(f"<w:rPr {NSDECL}>{inner}</w:rPr>")
        reorder(element, RPR_ORDER)
        return element

    def _append_run(self, paragraph, text: str, rpr) -> Any:
        run = parse_xml(f'<w:r {NSDECL}><w:t xml:space="preserve">{esc(text)}</w:t></w:r>')
        if rpr is not None:
            run.insert(0, copy.deepcopy(rpr))
        paragraph._p.append(run)
        return run

    def _append_break(self, paragraph) -> None:
        paragraph._p.append(parse_xml(f"<w:r {NSDECL}><w:br/></w:r>"))

    # --------------------------------------------------------- normalize
    def _norm(self, text: str) -> str:
        result = normalize_text(
            text,
            canonical=self._canonical,
            zwnj=self._zwnj,
            digits=self._digits,
            quotes=self._quotes,
        )
        for key, value in result.counts.items():
            self.norm_counts[key] = self.norm_counts.get(key, 0) + value
        for sample in result.samples:
            if sample not in self.norm_samples:
                self.norm_samples.append(sample)
        return result.text

    def _warn(self, code: WarningCode, message: str) -> None:
        self.warnings.append(message)
        self.warning_items.append(WarningItem(code, message))

    # ------------------------------------------------------------- assets
    def _resolve_asset(self, src: str) -> Path | None:
        if not src or re.match(r"^[a-z]+://", src, re.IGNORECASE):
            if src:
                self._warn(WarningCode.IMAGE_REMOTE_IGNORED, f"تصویر اینترنتی نادیده گرفته شد: {src}")
            return None
        if self.options.get("restrict_assets"):
            return self._resolve_restricted_asset(src)
        for candidate in (self.base_dir / src, Path(src)):
            try:
                if candidate.is_file():
                    return candidate.resolve()
            except OSError:
                continue
        return None

    def _resolve_restricted_asset(self, src: str) -> Path | None:
        """فقط مسیر نسبی داخل base_dir؛ مسیر مطلق، پیمایش و لینک بیرون‌زننده رد می‌شود."""
        raw = src.strip()
        parts = raw.replace("\\", "/").split("/")
        unsafe = (
            not raw
            or "\x00" in raw
            or raw.startswith(("/", "\\"))
            or bool(re.match(r"^[A-Za-z]:", raw))
            or ".." in parts
        )
        if unsafe:
            self._warn(
                WarningCode.IMAGE_PATH_BLOCKED,
                f"مسیر تصویر مجاز نیست و نادیده گرفته شد: {src}",
            )
            return None
        try:
            root = self.base_dir.resolve()
            relative = Path(*[part for part in parts if part not in ("", ".")])
            candidate = (root / relative).resolve()
        except (OSError, ValueError):
            self._warn(
                WarningCode.IMAGE_PATH_BLOCKED,
                f"مسیر تصویر مجاز نیست و نادیده گرفته شد: {src}",
            )
            return None
        if not candidate.is_relative_to(root):
            self._warn(
                WarningCode.IMAGE_PATH_BLOCKED,
                f"مسیر تصویر مجاز نیست و نادیده گرفته شد: {src}",
            )
            return None
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            pass
        return None

    def _register_footnote(self, key: str) -> int:
        if key not in self._footnote_numbers:
            self._footnote_order.append(key)
            self._footnote_numbers[key] = len(self._footnote_order)
        return self._footnote_numbers[key]


def _to_persian_digits(value: int) -> str:
    return "".join("۰۱۲۳۴۵۶۷۸۹"[int(ch)] if ch.isdigit() else ch for ch in str(value))
