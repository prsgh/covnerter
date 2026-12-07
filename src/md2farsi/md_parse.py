"""تحلیل مارک‌داون به نمایش میانی (IR) با markdown-it-py."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from markdown_it import MarkdownIt

from . import ir
from .bidi import strip_markers

_FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
_FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:[ \t]*(.*)$")
_FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return _HTML_TAG_RE.sub("", text)


def _parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip().strip('"').strip("'")
        meta[key.strip().lower()] = value
    return meta, text[match.end():]


def _extract_footnotes(text: str) -> tuple[dict[str, str], str]:
    """تعریف‌های پانویس مارک‌داون را جدا می‌کند (v1: بخش پایانی)."""
    definitions: dict[str, str] = {}
    kept: list[str] = []
    current: str | None = None
    for line in text.splitlines():
        match = _FOOTNOTE_DEF_RE.match(line)
        if match:
            current = match.group(1)
            definitions[current] = match.group(2).strip()
            continue
        if current and line.startswith(("    ", "\t")) and line.strip():
            definitions[current] += " " + line.strip()
            continue
        current = None
        kept.append(line)
    return definitions, "\n".join(kept)


@dataclass
class _InlineState:
    bold: int = 0
    italic: int = 0
    strike: int = 0
    link: str | None = None


class _Parser:
    def __init__(self, *, html: bool = True):
        self.md = MarkdownIt("commonmark", {"html": html}).enable("table").enable("strikethrough")
        self.containers: list[list[ir.Block]] = []
        self.list_stack: list[ir.ListBlock] = []
        self.item_stack: list[list[ir.Block]] = []
        self.table: ir.Table | None = None
        self.row: list[list[ir.Inline]] | None = None
        self.row_aligns: list[str] = []
        self.cell: list[ir.Inline] | None = None
        self.pending_heading: int | None = None
        self.pending_paragraph = False
        self.footnotes: dict[str, str] = {}

    # ---------------------------------------------------------- helpers
    @property
    def target(self) -> list[ir.Block]:
        return self.containers[-1]

    def _add_block(self, block: ir.Block) -> None:
        if self.target is not None:
            self.target.append(block)

    # ---------------------------------------------------------- inline
    def _build_inlines(self, children: list) -> list[ir.Inline]:
        state = _InlineState()
        out: list[ir.Inline] = []

        def push(inline: ir.Inline) -> None:
            if (
                inline.kind == "text"
                and out
                and out[-1].kind == "text"
                and out[-1].bold == inline.bold
                and out[-1].italic == inline.italic
                and out[-1].strike == inline.strike
                and out[-1].link == inline.link
            ):
                out[-1].text += inline.text
            else:
                out.append(inline)

        for token in children or []:
            kind = token.type
            if kind == "text":
                self._push_text(out, token.content, state, push)
            elif kind == "text_special":
                self._push_text(out, token.content, state, push)
            elif kind == "code_inline":
                push(ir.Inline(kind="code", text=token.content))
            elif kind == "strong_open":
                state.bold += 1
            elif kind == "strong_close":
                state.bold = max(0, state.bold - 1)
            elif kind == "em_open":
                state.italic += 1
            elif kind == "em_close":
                state.italic = max(0, state.italic - 1)
            elif kind in ("s_open", "del_open"):
                state.strike += 1
            elif kind in ("s_close", "del_close"):
                state.strike = max(0, state.strike - 1)
            elif kind == "link_open":
                state.link = token.attrGet("href") or ""
            elif kind == "link_close":
                state.link = None
            elif kind == "image":
                alt = "".join(child.content for child in (token.children or []) if child.type in ("text", "code_inline"))
                push(
                    ir.Inline(
                        kind="image",
                        src=token.attrGet("src") or "",
                        alt=token.content or alt,
                        title=token.attrGet("title") or "",
                    )
                )
            elif kind == "softbreak":
                push(
                    ir.Inline(
                        kind="text",
                        text=" ",
                        bold=state.bold > 0,
                        italic=state.italic > 0,
                        strike=state.strike > 0,
                        link=state.link,
                    )
                )
            elif kind == "hardbreak":
                push(ir.Inline(kind="br"))
            elif kind == "html_inline":
                text = _strip_html(token.content)
                if text:
                    self._push_text(out, text, state, push)
        return out

    def _push_text(self, out: list[ir.Inline], text: str, state: _InlineState, push) -> None:
        text = strip_markers(text)
        if not text:
            return
        parts = _FOOTNOTE_REF_RE.split(text)
        # split با یک گروه: متن، شناسه، متن، شناسه، ...
        for index, part in enumerate(parts):
            if not part:
                continue
            if index % 2 == 1:
                push(ir.Inline(kind="footnote", text=part.strip()))
                continue
            push(
                ir.Inline(
                    kind="text",
                    text=part,
                    bold=state.bold > 0,
                    italic=state.italic > 0,
                    strike=state.strike > 0,
                    link=state.link,
                )
            )

    # ---------------------------------------------------------- main
    def parse(self, text: str) -> ir.Document:
        meta, body = _parse_front_matter(text)
        self.footnotes, body = _extract_footnotes(body)
        tokens = self.md.parse(body)

        doc = ir.Document()
        self.containers = [doc.blocks]

        for token in tokens:
            kind = token.type
            if kind == "heading_open":
                self.pending_heading = int(token.tag[1])
            elif kind == "paragraph_open":
                self.pending_paragraph = True
            elif kind == "paragraph_close":
                self.pending_paragraph = False
            elif kind == "inline":
                self._handle_inline(token)
            elif kind in ("fence", "code_block"):
                language = (token.info or "").strip().split()[:1]
                self._add_block(
                    ir.CodeBlock(text=token.content.rstrip("\n"), lang=language[0] if language else "")
                )
            elif kind == "bullet_list_open":
                self._open_list(ordered=False, start=1)
            elif kind == "ordered_list_open":
                start = token.attrGet("start")
                self._open_list(ordered=True, start=int(start) if start else 1)
            elif kind in ("bullet_list_close", "ordered_list_close"):
                self._close_list()
            elif kind == "list_item_open":
                blocks: list[ir.Block] = []
                self.containers.append(blocks)
                self.item_stack.append(blocks)
            elif kind == "list_item_close":
                blocks = self.item_stack.pop()
                self.containers.pop()
                if self.list_stack:
                    self.list_stack[-1].items.append(blocks)
            elif kind == "blockquote_open":
                self.containers.append([])
            elif kind == "blockquote_close":
                blocks = self.containers.pop()
                if blocks:
                    self._add_block(ir.Quote(blocks=blocks))
            elif kind == "hr":
                self._add_block(ir.Rule())
            elif kind == "table_open":
                self.table = ir.Table()
                self.containers.append([])  # جدول بلوک درون‌خطی ندارد
            elif kind == "thead_open":
                pass
            elif kind == "tr_open":
                self.row = []
                self.row_aligns = []
            elif kind in ("th_open", "td_open"):
                self.cell = []
                self.row_aligns.append(self.cell_align(token) or "")
            elif kind in ("th_close", "td_close"):
                if self.row is not None and self.cell is not None:
                    self.row.append(self.cell)
                self.cell = None
            elif kind == "tr_close":
                if self.table is not None and self.row is not None:
                    if not self.table.header and not self.table.rows:
                        self.table.header = self.row
                        self.table.aligns = list(self.row_aligns)
                    else:
                        self.table.rows.append(self.row)
                self.row = None
            elif kind == "table_close":
                if self.table is not None:
                    self.containers.pop()
                    if self.table.header or self.table.rows:
                        self._add_block(self.table)
                self.table = None
            elif kind == "html_block":
                text = _strip_html(token.content).strip()
                if text:
                    self._add_block(ir.Paragraph(inlines=[ir.Inline(kind="text", text=text)]))

        if self.footnotes:
            items = [
                (key, [ir.Inline(kind="text", text=value)])
                for key, value in self.footnotes.items()
            ]
            doc.footnotes = items
            doc.blocks.append(ir.Footnotes(items=items))

        doc.meta = meta
        doc.title = meta.get("title", "")
        doc.subtitle = meta.get("subtitle", "")
        doc.author = meta.get("author", "")
        doc.date = meta.get("date", "")
        if not doc.title:
            for block in doc.blocks:
                if isinstance(block, ir.Heading) and block.level == 1:
                    doc.title = ir.inline_plain_text(block.inlines)
                    break
        return doc

    @staticmethod
    def cell_align(token) -> str | None:
        style = token.attrGet("style") or ""
        match = re.search(r"text-align:\s*(left|center|right)", style)
        return match.group(1) if match else None

    def _open_list(self, *, ordered: bool, start: int) -> None:
        block = ir.ListBlock(ordered=ordered, start=start)
        self._add_block(block)
        self.list_stack.append(block)
        self.containers.append([])  # نگه‌دارندهٔ موقت

    def _close_list(self) -> None:
        if self.list_stack:
            self.list_stack.pop()
        if len(self.containers) > 1:
            self.containers.pop()

    def _handle_inline(self, token) -> None:
        if self.cell is not None:
            self.cell = self._build_inlines(token.children)
            return
        inlines = self._build_inlines(token.children)
        if self.pending_heading is not None:
            self._add_block(ir.Heading(level=self.pending_heading, inlines=inlines))
            self.pending_heading = None
            return
        if len(inlines) == 1 and inlines[0].kind == "image":
            image = inlines[0]
            self._add_block(ir.ImageBlock(src=image.src or "", alt=image.alt, title=image.title))
            return
        self._add_block(ir.Paragraph(inlines=inlines))


def parse_markdown(text: str, *, html: bool = True) -> ir.Document:
    """مارک‌داون را به :class:`ir.Document` تبدیل می‌کند."""
    if not text or not text.strip():
        return ir.Document()
    parser = _Parser(html=html)
    try:
        return parser.parse(text)
    except Exception:  # مارک‌داون بدشکل نباید traceback بدهد
        return ir.Document(blocks=[ir.Paragraph(inlines=[ir.Inline(kind="text", text=text.strip())])])
