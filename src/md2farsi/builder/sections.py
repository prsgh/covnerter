"""بخش‌های ابتدایی و پایانی سند: جلد، فهرست مطالب و build."""

from __future__ import annotations

from typing import Any

from docx.oxml import parse_xml

from .. import ir
from ..bidi import split_runs
from .base import NSDECL, jc_value
from .inlines import InlineMixin


class SectionMixin(InlineMixin):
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
            self._append_run(title_p, segment, self._rpr(rtl=is_rtl))
        if document.subtitle:
            subtitle = self._new_paragraph('<w:pStyle w:val="Subtitle"/><w:bidi/><w:jc w:val="center"/>')
            for segment, is_rtl in split_runs(self._norm(document.subtitle)):
                self._append_run(subtitle, segment, self._rpr(rtl=is_rtl))
        for line in (document.author, document.date):
            if not line:
                continue
            paragraph = self._new_paragraph(
                '<w:bidi/><w:spacing w:before="120" w:after="0" w:line="240" w:lineRule="auto"/>'
                '<w:jc w:val="center"/>'
            )
            for segment, is_rtl in split_runs(self._norm(line)):
                self._append_run(paragraph, segment, self._rpr(rtl=is_rtl))
        page_break = self._new_paragraph("<w:bidi/>")
        page_break._p.append(parse_xml(f'<w:r {NSDECL}><w:br w:type="page"/></w:r>'))

    def _render_toc(self) -> None:
        title = self.profile.get("toc.title", "فهرست مطالب")
        heading = ir.Heading(level=1, inlines=[ir.Inline(kind="text", text=str(title))])
        self._render_heading(heading)
        depth = int(self.profile.get("toc.depth", 3))
        paragraph = self._new_paragraph(
            f'<w:pStyle w:val="BodyText"/><w:bidi/><w:jc w:val="{jc_value("right")}"/>'
        )
        paragraph._p.append(parse_xml(f'<w:r {NSDECL}><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'))
        paragraph._p.append(
            parse_xml(
                f'<w:r {NSDECL}><w:instrText xml:space="preserve"> TOC \\o "1-{depth}" \\h \\z \\u </w:instrText></w:r>'
            )
        )
        paragraph._p.append(parse_xml(f'<w:r {NSDECL}><w:fldChar w:fldCharType="separate"/></w:r>'))
        self._append_run(
            paragraph,
            "برای ساختن فهرست، در Word کلید F9 را بزنید.",
            self._rpr(rtl=True, color="808080"),
        )
        paragraph._p.append(parse_xml(f'<w:r {NSDECL}><w:fldChar w:fldCharType="end"/></w:r>'))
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
