"""نوشتن محتوای درون‌خطی در پاراگراف: متن، کد، لینک، تصویر و پانویس."""

from __future__ import annotations

import copy

from docx.oxml import parse_xml
from docx.shared import Emu

from .. import ir
from ..bidi import split_runs, strip_markers
from ..diagnostics import WarningCode
from ..normalize import normalize_text
from ..ooxml import esc
from .base import NSDECL, RT_HYPERLINK, DocBuilderBase, _to_persian_digits


class InlineMixin(DocBuilderBase):
    def _write_inlines(self, paragraph, inlines: list[ir.Inline], *, base_rtl: bool = True) -> None:
        for inline in inlines:
            if inline.kind == "image":
                self._write_inline_image(paragraph, inline)
            elif inline.kind == "code":
                text = normalize_text(inline.text, canonical=False, zwnj="off", digits="off").text
                self._append_run(paragraph, text, self._rpr(rtl=False, mono=True))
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
            self._warn(WarningCode.LINK_NOT_REGISTERED, f"لینک ثبت نشد: {url}")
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
            self._warn(WarningCode.IMAGE_NOT_FOUND, f"تصویر پیدا نشد: {inline.src}")
            self._append_run(paragraph, f"[تصویر: {inline.alt or inline.src}]", self._rpr(rtl=True))
            return
        try:
            run = paragraph.add_run()
            width = Emu(self.text_width * 635)
            run.add_picture(str(path), width=width)
        except Exception as exc:  # تصویر خراب
            self._warn(WarningCode.IMAGE_INSERT_FAILED, f"تصویر درج نشد ({path.name}): {exc}")
            self._append_run(paragraph, f"[تصویر: {inline.alt or path.name}]", self._rpr(rtl=True))
