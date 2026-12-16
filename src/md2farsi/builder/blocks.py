"""رندر بلوک‌های سند: تیتر، پاراگراف، کد، فهرست، نقل‌قول، خط و تصویر."""

from __future__ import annotations

from docx.shared import Emu

from .. import ir
from ..bidi import split_runs, strip_markers
from ..diagnostics import WarningCode
from ..ooxml import twips_points
from ..style_registry import NUM_BULLET_ID, NUM_DECIMAL_ID
from .base import _to_persian_digits, jc_value
from .inlines import InlineMixin


class BlockMixin(InlineMixin):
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
        # اندازه، رنگ و فونت تیتر از استایل HeadingN می‌آید تا در Word قابل
        # تغییر باشد؛ روی run چیزی جز جهت و تأکید نوشته نمی‌شود.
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
                    self._rpr(rtl=is_rtl, italic=inline.italic),
                )
        if not block.inlines:
            self._append_run(paragraph, "‌", self._rpr(rtl=True))

    def _render_code(self, block: ir.CodeBlock) -> None:
        paragraph = self._new_paragraph(
            '<w:pStyle w:val="Code"/><w:keepLines/><w:bidi w:val="0"/>'
            '<w:spacing w:before="80" w:after="120" w:line="240" w:lineRule="auto"/>'
            '<w:ind w:left="170" w:right="170"/><w:jc w:val="left"/>'
        )
        lines = block.text.split("\n") if block.text else [""]
        rpr = self._rpr(rtl=False)
        for index, line in enumerate(lines):
            if index:
                self._append_break(paragraph)
            self._append_run(paragraph, line, rpr)

    def _render_list(self, block: ir.ListBlock, *, depth: int = 0) -> None:
        num_id = NUM_DECIMAL_ID if block.ordered else NUM_BULLET_ID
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
            self._warn(WarningCode.IMAGE_NOT_FOUND, f"تصویر پیدا نشد: {block.src}")
            self._append_run(paragraph, f"[تصویر: {block.alt or block.src}]", self._rpr(rtl=True))
            return
        try:
            paragraph.add_run().add_picture(str(path), width=Emu(self.text_width * 635))
        except Exception as exc:
            self._warn(WarningCode.IMAGE_INSERT_FAILED, f"تصویر درج نشد ({path.name}): {exc}")
            self._append_run(paragraph, f"[تصویر: {block.alt or path.name}]", self._rpr(rtl=True))
            return
        if block.alt:
            caption = self._new_paragraph(
                '<w:pStyle w:val="Caption"/><w:bidi/>'
                '<w:spacing w:after="200" w:line="240" w:lineRule="auto"/>'
                '<w:jc w:val="center"/>'
            )
            for segment, is_rtl in split_runs(self._norm(block.alt)):
                self._append_run(paragraph=caption, text=segment, rpr=self._rpr(rtl=is_rtl))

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
