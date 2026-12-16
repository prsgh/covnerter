"""ساخت بدنهٔ docx از IR: استایل‌ها، bidi، جدول، لیست، تصویر و لینک."""

from __future__ import annotations

from .base import (
    NSDECL,
    PAGE_SIZES,
    RT_HYPERLINK,
    BuildError,
    DocBuilderBase,
    jc_value,
)
from .blocks import BlockMixin
from .inlines import InlineMixin
from .sections import SectionMixin
from .tables import TableMixin


class DocBuilder(TableMixin, SectionMixin, BlockMixin):
    """سازندهٔ سند Word؛ رفتار قبلی را با ماژول‌های کوچک‌تر حفظ می‌کند."""


__all__ = [
    "BuildError",
    "DocBuilder",
    "DocBuilderBase",
    "InlineMixin",
    "NSDECL",
    "PAGE_SIZES",
    "RT_HYPERLINK",
    "BlockMixin",
    "SectionMixin",
    "TableMixin",
    "jc_value",
]
