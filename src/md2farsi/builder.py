"""ساخت بدنهٔ docx از IR: استایل‌ها، bidi، جدول، لیست، تصویر و لینک."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Twips

from . import ir
from .bidi import has_rtl, split_runs, strip_markers
from .normalize import normalize_text
from .ooxml import (
    color_hex,
    esc,
    half_points,
    reorder,
    TCPR_ORDER,
    TBLPR_ORDER,
    TRPR_ORDER,
    PPR_ORDER,
    RPR_ORDER,
    SECTPR_ORDER,
    twips_cm,
    twips_points,
)
from .theme import Profile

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


class DocBuilder:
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
                f'<w:r {NSDECL}><w:rPr><w:rFonts w:ascii="{esc(self.profile.latin_font)}" '
                f'w:hAnsi="{esc(self.profile.latin_font)}" w:cs="{esc(self.profile.persian_font)}"/>'
                '<w:sz w:val="18"/><w:szCs w:val="18"/><w:rtl/></w:rPr>'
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
        if mono:
            font = self.profile.mono_font
            fonts = f'<w:rFonts w:ascii="{esc(font)}" w:hAnsi="{esc(font)}" w:cs="{esc(font)}"/>'
        else:
            fonts = (
                f'<w:rFonts w:ascii="{esc(self.profile.latin_font)}" '
                f'w:hAnsi="{esc(self.profile.latin_font)}" '
                f'w:cs="{esc(self.profile.persian_font)}"/>'
            )
        parts = [fonts]
        if link:
            parts.append('<w:rStyle w:val="Hyperlink"/>')
        if bold:
            parts.append("<w:b/><w:bCs/>")
        if italic:
            parts.append("<w:i/><w:iCs/>")
        if strike:
            parts.append("<w:strike/>")
        if mono:
            parts.append("<w:noProof/>")
        if color:
            parts.append(f'<w:color w:val="{color_hex(color)}"/>')
        if size is None:
            size = self.profile.body_size
        half = half_points(size)
        parts.append(f'<w:sz w:val="{half}"/><w:szCs w:val="{half}"/>')
        if link:
            parts.append('<w:u w:val="single"/>')
        if code_shade:
            parts.append(
                '<w:shd w:val="clear" w:color="auto" w:fill="'
                + color_hex(self.profile.get("code.fill"), "F1F2F4")
                + '"/>'
            )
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

    # ------------------------------------------------------------ inlines
    def _write_inlines(self, paragraph, inlines: list[ir.Inline], *, base_rtl: bool = True) -> None:
        for inline in inlines:
            if inline.kind == "image":
                self._write_inline_image(paragraph, inline)
            elif inline.kind == "code":
                text = normalize_text(inline.text, canonical=False, zwnj="off", digits="off").text
                self._append_run(
                    paragraph,
                    text,
                    self._rpr(rtl=False, mono=True, code_shade=True, size=self.profile.body_size - 1),
                )
            elif inline.kind == "br":
                self._append_break(paragraph)
            elif inline.kind == "footnote":
                number = self._register_footnote(inline.text)
                self._append_run(
                    paragraph,
                    _to_persian_digits(number),
                    self._rpr(rtl=True, superscript=True),
                )
            else:
                text = strip_markers(self._norm(inline.text))
                if not text:
                    continue
                style = self._rpr(
                    rtl=True,
                    bold=inline.bold,
                    italic=inline.italic,
                    strike=inline.strike,
                    link=bool(inline.link),
                )
                if inline.link:
                    self._write_hyperlink(paragraph, text, inline.link, style)
                    continue
                for segment, is_rtl in split_runs(text):
                    if is_rtl:
                        self._append_run(paragraph, segment, style)
                    else:
                        self._append_run(
                            paragraph,
                            segment,
                            self._rpr(
                                rtl=False,
                                bold=inline.bold,
                                italic=inline.italic,
                                strike=inline.strike,
                            ),
                        )

    def _write_hyperlink(self, paragraph, text: str, url: str, rpr) -> None:
        try:
            rel_id = paragraph.part.relate_to(url, RT_HYPERLINK, is_external=True)
        except Exception:
            self.warnings.append(f"لینک ثبت نشد: {url}")
            self._append_run(paragraph, text, rpr)
            return
        hyperlink = parse_xml(
            f'<w:hyperlink {NSDECL} r:id="{rel_id}" w:history="1"/>'
        )
        for segment, is_rtl in split_runs(text):
            style = rpr if is_rtl else self._rpr(rtl=False, link=True)
            run = parse_xml(
                f'<w:r {NSDECL}><w:t xml:space="preserve">{esc(segment)}</w:t></w:r>'
            )
            run.insert(0, copy.deepcopy(style))
            hyperlink.append(run)
        paragraph._p.append(hyperlink)

    def _write_inline_image(self, paragraph, inline: ir.Inline) -> None:
        path = self._resolve_asset(inline.src or "")
        if path is None:
            self.warnings.append(f"تصویر پیدا نشد: {inline.src}")
            self._append_run(paragraph, f"[تصویر: {inline.alt or inline.src}]", self._rpr(rtl=True))
            return
        try:
            run = paragraph.add_run()
            width = Emu(self.text_width * 635)
            run.add_picture(str(path), width=width)
        except Exception as exc:  # تصویر خراب
            self.warnings.append(f"تصویر درج نشد ({path.name}): {exc}")
            self._append_run(paragraph, f"[تصویر: {inline.alt or path.name}]", self._rpr(rtl=True))

    def _resolve_asset(self, src: str) -> Path | None:
        if not src or re.match(r"^[a-z]+://", src, re.IGNORECASE):
            if src:
                self.warnings.append(f"تصویر اینترنتی نادیده گرفته شد: {src}")
            return None
        for candidate in (self.base_dir / src, Path(src)):
            try:
                if candidate.is_file():
                    return candidate.resolve()
            except OSError:
                continue
        return None

    def _register_footnote(self, key: str) -> int:
        if key not in self._footnote_numbers:
            self._footnote_order.append(key)
            self._footnote_numbers[key] = len(self._footnote_order)
        return self._footnote_numbers[key]

    # ------------------------------------------------------------- blocks
    def _render_blocks(self, blocks: list[ir.Block], *, indent: int = 0, quote: bool = False) -> None:
        for block in blocks:
            self._render_block(block, indent=indent, quote=quote)

    def _render_block(self, block: ir.Block, *, indent: int = 0, quote: bool = False) -> None:
        if isinstance(block, ir.Heading):
            self._render_heading(block)
        elif isinstance(block, ir.Paragraph):
            paragraph = self._paragraph(quote=quote, indent=indent)
            self._write_inlines(paragraph, block.inlines)
            if not block.inlines:
                self._append_run(paragraph, "", self._rpr(rtl=True))
        elif isinstance(block, ir.CodeBlock):
            self._render_code(block)
        elif isinstance(block, ir.ListBlock):
            self._render_list(block, depth=indent)
        elif isinstance(block, ir.Quote):
            self._render_blocks(block.blocks, indent=indent, quote=True)
        elif isinstance(block, ir.Table):
            self._render_table(block)
        elif isinstance(block, ir.Rule):
            self._render_rule()
        elif isinstance(block, ir.ImageBlock):
            self._render_image_block(block)
        elif isinstance(block, ir.Footnotes):
            self._render_footnotes_block(block)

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
    ):
        profile = self.profile
        if quote:
            style = "Quote"
        align_value = align or {"justify": "both", "right": "right", "left": "left"}.get(
            str(profile.get("paragraph.align", "justify")), "both"
        )
        parts = [f'<w:pStyle w:val="{style}"/>']
        if keep_next:
            parts.append("<w:keepNext/>")
        if page_break_before:
            parts.append("<w:pageBreakBefore/>")
        if numbering:
            num_id, level = numbering
            parts.append(
                f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{num_id}"/></w:numPr>'
            )
        if bidi:
            parts.append("<w:bidi/>")
        else:
            parts.append('<w:bidi w:val="0"/>')
        after = twips_points(float(profile.get("paragraph.space_after", 6)))
        line = int(round(profile.line_spacing * 240))
        parts.append(
            f'<w:spacing w:after="{after}" w:line="{line}" w:lineRule="auto"/>'
        )
        if indent and not numbering:
            parts.append(f'<w:ind w:right="{360 * indent}"/>')
        if profile.get("paragraph.overflow_punct", True) and bidi:
            parts.append("<w:overflowPunct/>")
        parts.append(f'<w:jc w:val="{jc_value(align_value, bidi=bidi)}"/>')
        return self._new_paragraph("".join(parts))

    def _render_heading(self, block: ir.Heading) -> None:
        level = max(1, min(6, block.level))
        paragraph = self.doc.add_paragraph()
        self._set_ppr(
            paragraph,
            f'<w:pStyle w:val="Heading{level}"/><w:keepNext/><w:keepLines/><w:bidi/>'
            f'<w:outlineLvl w:val="{level - 1}"/>'
            f'<w:jc w:val="{jc_value("right")}"/>',
        )
        config = self.profile.heading(level)
        size = float(config.get("size", self.profile.body_size + 4))
        color = color_hex(config.get("color"), "1F3864")
        for inline in block.inlines:
            if inline.kind == "image":
                continue
            text = strip_markers(self._norm(inline.text))
            if not text:
                continue
            for segment, is_rtl in split_runs(text):
                self._append_run(
                    paragraph,
                    segment,
                    self._rpr(rtl=is_rtl, bold=True, italic=inline.italic, color=color, size=size),
                )
        if not block.inlines:
            self._append_run(paragraph, "‌", self._rpr(rtl=True, size=size))

    def _render_code(self, block: ir.CodeBlock) -> None:
        paragraph = self._new_paragraph(
            '<w:pStyle w:val="Code"/><w:keepLines/><w:bidi w:val="0"/>'
            f'<w:spacing w:before="80" w:after="120" w:line="240" w:lineRule="auto"/>'
            '<w:ind w:left="170" w:right="170"/><w:jc w:val="left"/>'
        )
        lines = block.text.split("\n") if block.text else [""]
        rpr = self._rpr(rtl=False, mono=True, size=max(8.0, self.profile.body_size - 1.5))
        for index, line in enumerate(lines):
            if index:
                self._append_break(paragraph)
            self._append_run(paragraph, line, rpr)

    def _render_list(self, block: ir.ListBlock, *, depth: int = 0) -> None:
        num_id = 2 if block.ordered else 1
        level = min(depth, 8)
        for item in block.items:
            first_paragraph_done = False
            for sub in item:
                if isinstance(sub, ir.ListBlock):
                    self._render_list(sub, depth=depth + 1)
                elif isinstance(sub, ir.Paragraph) and not first_paragraph_done:
                    paragraph = self._paragraph(
                        style="ListNumber" if block.ordered else "ListBullet",
                        numbering=(num_id, level),
                    )
                    self._write_inlines(paragraph, sub.inlines)
                    first_paragraph_done = True
                else:
                    self._render_block(sub, indent=depth + 1)
            if not first_paragraph_done:
                self._paragraph(
                    style="ListNumber" if block.ordered else "ListBullet",
                    numbering=(num_id, level),
                )

    def _render_table(self, block: ir.Table) -> None:
        columns = max(
            [len(block.header)] + [len(row) for row in block.rows] + [1]
        )
        total_rows = len(block.rows) + (1 if block.header else 0)
        table = self.doc.add_table(rows=max(1, total_rows), cols=columns)
        try:
            table.style = "Table Grid"
        except Exception:
            pass
        table.autofit = True

        tbl = table._tbl
        tbl_pr = tbl.tblPr
        if tbl_pr.find(qn("w:bidiVisual")) is None:
            tbl_pr.append(parse_xml(f"<w:bidiVisual {NSDECL}/>"))
        if tbl_pr.find(qn("w:tblW")) is None:
            tbl_pr.append(
                parse_xml(f'<w:tblW {NSDECL} w:w="{self.text_width}" w:type="dxa"/>')
            )
        reorder(tbl_pr, TBLPR_ORDER)
        table.autofit = True

        widths = self._column_widths(block, columns)
        for index, width in enumerate(widths):
            try:
                table.columns[index].width = Twips(width)
            except Exception:
                pass

        all_rows = ([block.header] if block.header else []) + list(block.rows)
        for row_index, row in enumerate(all_rows):
            cells = table.rows[row_index].cells
            for column_index in range(columns):
                cell = cells[column_index]
                inlines = row[column_index] if column_index < len(row) else []
                is_header = bool(block.header) and row_index == 0
                self._fill_cell(
                    cell,
                    inlines,
                    width=widths[column_index],
                    align=(block.aligns[column_index] if column_index < len(block.aligns) else "right"),
                    header=is_header,
                )
            if is_header:
                tr_pr = table.rows[row_index]._tr.get_or_add_trPr()
                tr_pr.append(parse_xml(f"<w:tblHeader {NSDECL}/>"))
                reorder(tr_pr, TRPR_ORDER)
            tr_pr = table.rows[row_index]._tr.get_or_add_trPr()
            tr_pr.append(parse_xml(f"<w:cantSplit {NSDECL}/>"))
            reorder(tr_pr, TRPR_ORDER)

        self._new_paragraph(
            "<w:bidi/><w:spacing w:after=\"0\" w:line=\"120\" w:lineRule=\"auto\"/>"
            f'<w:jc w:val="{jc_value("right")}"/><w:rPr><w:sz w:val="4"/></w:rPr>'
        )

    def _column_widths(self, block: ir.Table, columns: int) -> list[int]:
        weights: list[int] = []
        for index in range(columns):
            longest = 4
            for row in ([block.header] if block.header else []) + list(block.rows):
                if index < len(row):
                    longest = max(longest, len(ir.inline_plain_text(row[index])))
            weights.append(min(max(longest, 6), 48))
        total = sum(weights) or 1
        widths = [int(self.text_width * weight / total) for weight in weights]
        widths[-1] += self.text_width - sum(widths)
        return widths

    def _fill_cell(self, cell, inlines: list[ir.Inline], *, width: int, align: str, header: bool) -> None:
        tc_pr = cell._tc.get_or_add_tcPr()
        if tc_pr.find(qn("w:tcW")) is None:
            tc_pr.append(parse_xml(f'<w:tcW {NSDECL} w:w="{width}" w:type="dxa"/>'))
        if header:
            fill = color_hex(self.profile.get("table.header_fill"), "E8EEF7")
            if tc_pr.find(qn("w:shd")) is None:
                tc_pr.append(
                    parse_xml(
                        f'<w:shd {NSDECL} w:val="clear" w:color="auto" w:fill="{fill}"/>'
                    )
                )
        reorder(tc_pr, TCPR_ORDER)

        paragraph = cell.paragraphs[0]
        jc = jc_value(
            {"left": "left", "center": "center", "right": "right"}.get(align, "right")
        )
        self._set_ppr(
            paragraph,
            f'<w:bidi/><w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
            f'<w:jc w:val="{jc}"/>',
        )
        for inline in inlines:
            if inline.kind == "image":
                continue
            text = strip_markers(self._norm(inline.text))
            if not text:
                continue
            for segment, is_rtl in split_runs(text):
                self._append_run(
                    paragraph,
                    segment,
                    self._rpr(rtl=is_rtl, bold=inline.bold or header, italic=inline.italic),
                )

    def _render_rule(self) -> None:
        self._new_paragraph(
            '<w:pStyle w:val="BodyText"/><w:bidi/>'
            '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="A6B4C8"/></w:pBdr>'
            '<w:spacing w:before="60" w:after="120" w:line="240" w:lineRule="auto"/>'
            f'<w:jc w:val="{jc_value("right")}"/>'
        )

    def _render_image_block(self, block: ir.ImageBlock) -> None:
        paragraph = self._new_paragraph(
            '<w:bidi/><w:spacing w:before="120" w:after="40" w:line="240" w:lineRule="auto"/>'
            '<w:jc w:val="center"/>'
        )
        path = self._resolve_asset(block.src)
        if path is None:
            self.warnings.append(f"تصویر پیدا نشد: {block.src}")
            self._append_run(paragraph, f"[تصویر: {block.alt or block.src}]", self._rpr(rtl=True))
            return
        try:
            paragraph.add_run().add_picture(str(path), width=Emu(self.text_width * 635))
        except Exception as exc:
            self.warnings.append(f"تصویر درج نشد ({path.name}): {exc}")
            self._append_run(paragraph, f"[تصویر: {block.alt or path.name}]", self._rpr(rtl=True))
            return
        if block.alt:
            caption = self._new_paragraph(
                '<w:pStyle w:val="Caption"/><w:bidi/>'
                '<w:spacing w:after="200" w:line="240" w:lineRule="auto"/>'
                '<w:jc w:val="center"/>'
            )
            for segment, is_rtl in split_runs(self._norm(block.alt)):
                self._append_run(
                    paragraph=caption,
                    text=segment,
                    rpr=self._rpr(rtl=is_rtl, size=max(8.0, self.profile.body_size - 1.5)),
                )

    def _render_footnotes_block(self, block: ir.Footnotes) -> None:
        items = {key: inlines for key, inlines in block.items}
        keys = self._footnote_order or list(items)
        if not keys:
            return
        heading = ir.Heading(level=2, inlines=[ir.Inline(kind="text", text="پی‌نوشت‌ها")])
        self._render_heading(heading)
        for key in keys:
            inlines = items.get(key, [])
            number = self._register_footnote(key)
            paragraph = self._paragraph(align="right")
            self._append_run(
                paragraph,
                _to_persian_digits(number) + ". ",
                self._rpr(rtl=True, bold=True),
            )
            self._write_inlines(paragraph, inlines)

    # -------------------------------------------------------------- cover
    def _render_cover(self, document: ir.Document) -> None:
        title = document.title or ""
        if not title and not document.subtitle:
            return
        spacer = self._new_paragraph(
            '<w:bidi/><w:spacing w:before="2400" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/>'
        )
        self._append_run(spacer, "", self._rpr(rtl=True))
        title_p = self._new_paragraph(
            '<w:pStyle w:val="Title"/><w:bidi/><w:spacing w:after="240" w:line="360" w:lineRule="auto"/>'
            '<w:jc w:val="center"/>'
        )
        for segment, is_rtl in split_runs(self._norm(title)):
            self._append_run(
                title_p,
                segment,
                self._rpr(rtl=is_rtl, bold=True, color="1F3864", size=self.profile.body_size + 10),
            )
        if document.subtitle:
            subtitle = self._new_paragraph('<w:pStyle w:val="Subtitle"/><w:bidi/><w:jc w:val="center"/>')
            for segment, is_rtl in split_runs(self._norm(document.subtitle)):
                self._append_run(subtitle, segment, self._rpr(rtl=is_rtl, size=self.profile.body_size + 3))
        for line in (document.author, document.date):
            if not line:
                continue
            paragraph = self._new_paragraph(
                '<w:bidi/><w:spacing w:before="120" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/>'
            )
            for segment, is_rtl in split_runs(self._norm(line)):
                self._append_run(paragraph, segment, self._rpr(rtl=is_rtl))
        page_break = self._new_paragraph("<w:bidi/>")
        page_break._p.append(
            parse_xml(f'<w:r {NSDECL}><w:br w:type="page"/></w:r>')
        )

    def _render_toc(self) -> None:
        title = self.profile.get("toc.title", "فهرست مطالب")
        heading = ir.Heading(level=1, inlines=[ir.Inline(kind="text", text=str(title))])
        self._render_heading(heading)
        depth = int(self.profile.get("toc.depth", 3))
        paragraph = self._new_paragraph(
            '<w:pStyle w:val="BodyText"/><w:bidi/>'
            f'<w:jc w:val="{jc_value("right")}"/>'
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:instrText xml:space="preserve"> TOC \\o "1-{depth}" \\h \\z \\u </w:instrText></w:r>'
            )
        )
        paragraph._p.append(
            parse_xml(f'<w:r {NSDECL}><w:fldChar w:fldCharType="separate"/></w:r>')
        )
        self._append_run(
            paragraph,
            "برای ساختن فهرست، در Word کلید F9 را بزنید.",
            self._rpr(rtl=True, color="808080"),
        )
        paragraph._p.append(
            parse_xml(f'<w:r {NSDECL}><w:fldChar w:fldCharType="end"/></w:r>')
        )
        self._new_paragraph("<w:bidi/>")._p.append(
            parse_xml(f'<w:r {NSDECL}><w:br w:type="page"/></w:r>')
        )

    # --------------------------------------------------------------- build
    def build(self, document: ir.Document) -> Any:
        if self.options.get("cover") or self.profile.get("cover.enabled", False):
            self._render_cover(document)
        if self.options.get("toc") or self.profile.get("toc.enabled", False):
            self._render_toc()
        self._render_blocks(document.blocks)
        if not document.blocks:
            paragraph = self._paragraph()
            self._append_run(paragraph, "سند خالی است.", self._rpr(rtl=True, color="808080"))
        return self.doc


def _to_persian_digits(value: int) -> str:
    return "".join("۰۱۲۳۴۵۶۷۸۹"[int(ch)] if ch.isdigit() else ch for ch in str(value))
