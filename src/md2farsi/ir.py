"""نمایش میانی (IR) سند: خروجی تحلیل مارک‌داون و ورودی سازندهٔ docx."""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------- inline
@dataclass
class Inline:
    """یک قطعه متن درون‌خطی."""

    kind: str = "text"  # text | code | image | footnote
    text: str = ""
    bold: bool = False
    italic: bool = False
    strike: bool = False
    link: str | None = None
    src: str | None = None
    alt: str = ""
    title: str = ""

    def copy(self, **changes) -> Inline:
        data = dict(self.__dict__)
        data.update(changes)
        return Inline(**data)


def text_inline(text: str = "", **kw) -> Inline:
    return Inline(kind="text", text=text, **kw)


# ---------------------------------------------------------------- blocks
@dataclass
class Block:
    pass


@dataclass
class Heading(Block):
    level: int = 1
    inlines: list[Inline] = field(default_factory=list)


@dataclass
class Paragraph(Block):
    inlines: list[Inline] = field(default_factory=list)


@dataclass
class CodeBlock(Block):
    text: str = ""
    lang: str = ""


@dataclass
class Quote(Block):
    blocks: list[Block] = field(default_factory=list)


@dataclass
class ListBlock(Block):
    ordered: bool = False
    start: int = 1
    items: list[list[Block]] = field(default_factory=list)
    tight: bool = True


@dataclass
class Table(Block):
    header: list[list[Inline]] = field(default_factory=list)
    rows: list[list[list[Inline]]] = field(default_factory=list)
    aligns: list[str] = field(default_factory=list)  # left | center | right


@dataclass
class Rule(Block):
    pass


@dataclass
class ImageBlock(Block):
    src: str = ""
    alt: str = ""
    title: str = ""


@dataclass
class Footnotes(Block):
    """بخش «پی‌نوشت‌ها» در پایان سند (v1)."""

    items: list[tuple[str, list[Inline]]] = field(default_factory=list)


# ---------------------------------------------------------------- document
@dataclass
class Document:
    blocks: list[Block] = field(default_factory=list)
    title: str = ""
    subtitle: str = ""
    author: str = ""
    date: str = ""
    meta: dict[str, str] = field(default_factory=dict)
    footnotes: list[tuple[str, list[Inline]]] = field(default_factory=list)

    def walk(self):
        """پیمایش همهٔ بلوک‌ها، از جمله درون نقل‌قول و لیست."""
        yield from iter_blocks(self.blocks)


def iter_blocks(blocks: list[Block]):
    """پیمایش عمقی بلوک‌ها از جمله درون نقل‌قول‌ها و آیتم‌های تودرتوی فهرست."""
    for block in blocks:
        yield block
        if isinstance(block, Quote):
            yield from iter_blocks(block.blocks)
        elif isinstance(block, ListBlock):
            for item in block.items:
                yield from iter_blocks(item)


def inline_plain_text(inlines: list[Inline]) -> str:
    parts: list[str] = []
    for inline in inlines:
        if inline.kind == "image":
            parts.append(inline.alt or "")
        else:
            parts.append(inline.text)
    return "".join(parts)
