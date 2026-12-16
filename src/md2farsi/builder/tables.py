"""ساخت جدول‌های راست‌به‌چپ با سرستون تکرارشونده و عدم شکستن سطر."""

from __future__ import annotations

from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Twips

from .. import ir
from ..bidi import split_runs, strip_markers
from ..ooxml import TBLPR_ORDER, TCPR_ORDER, TRPR_ORDER, color_hex, reorder
from .base import NSDECL, jc_value
from .inlines import InlineMixin


class TableMixin(InlineMixin):
    def _render_table(self, block: ir.Table) -> None:
        columns = max([len(block.header)] + [len(row) for row in block.rows] + [1])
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
            tbl_pr.append(parse_xml(f'<w:tblW {NSDECL} w:w="{self.text_width}" w:type="dxa"/>'))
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
            is_header = bool(block.header) and row_index == 0
            for column_index in range(columns):
                cell = cells[column_index]
                inlines = row[column_index] if column_index < len(row) else []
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
            '<w:bidi/><w:spacing w:after="0" w:line="120" w:lineRule="auto"/>'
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
                tc_pr.append(parse_xml(f'<w:shd {NSDECL} w:val="clear" w:color="auto" w:fill="{fill}"/>'))
        reorder(tc_pr, TCPR_ORDER)

        paragraph = cell.paragraphs[0]
        jc = jc_value({"left": "left", "center": "center", "right": "right"}.get(align, "right"))
        self._set_ppr(
            paragraph,
            '<w:pStyle w:val="TableText"/><w:bidi/>'
            '<w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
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
