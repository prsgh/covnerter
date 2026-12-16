"""رجیستری مرکزی استایل‌ها: تنها منبع شناسه‌ها، نقش فونت، برچسب و جهت.

سازندهٔ Word (`stylesheet` و `builder`)، بررسی خروجی (`verify`)، پیش‌نمایش و
رابط کاربری برچسب‌ها و نقش‌ها را از این‌جا می‌خوانند تا افزودن یا تغییر یک
استایل فقط یک جا انجام شود.
"""

from __future__ import annotations

from dataclasses import dataclass

# نقش‌هایی که فونت جدا می‌گیرند؛ کلید همان نام در [fonts.styles] است.
FONT_ROLES: tuple[str, ...] = (
    "body",
    "title",
    "subtitle",
    "heading",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "quote",
    "code",
    "caption",
    "table",
    "list",
    "header",
    "footer",
)
HEADING_ROLES: tuple[str, ...] = ("h1", "h2", "h3", "h4", "h5", "h6")

ROLE_LABELS: dict[str, str] = {
    "body": "متن اصلی",
    "title": "عنوان سند",
    "subtitle": "زیرعنوان",
    "heading": "همهٔ تیترها (پایه)",
    "h1": "تیتر ۱",
    "h2": "تیتر ۲",
    "h3": "تیتر ۳",
    "h4": "تیتر ۴",
    "h5": "تیتر ۵",
    "h6": "تیتر ۶",
    "quote": "نقل‌قول",
    "code": "کد",
    "caption": "زیرنویس جدول و تصویر",
    "table": "متن جدول",
    "list": "فهرست",
    "header": "سرصفحه",
    "footer": "پاصفحه",
}


@dataclass(frozen=True)
class StyleSpec:
    """مشخصات یک استایل Word.

    ``rtl`` فقط برای استایل‌های پاراگرافی معنا دارد: ``True`` یعنی باید
    ``w:bidi`` داشته باشد و ``False`` یعنی پاراگراف چپ‌به‌راست است (مثل کد).
    """

    style_id: str
    kind: str  # paragraph | character | table
    font_role: str
    rtl: bool | None = None
    label: str = ""


def _paragraph(style_id: str, role: str, *, rtl: bool = True, label: str = "") -> StyleSpec:
    return StyleSpec(style_id, "paragraph", role, rtl, label or ROLE_LABELS[role])


STYLES: tuple[StyleSpec, ...] = (
    StyleSpec("Normal", "paragraph", "body", True, "متن پایه"),
    _paragraph("BodyText", "body"),
    StyleSpec("Title", "paragraph", "title", True, ROLE_LABELS["title"]),
    StyleSpec("Subtitle", "paragraph", "subtitle", True, ROLE_LABELS["subtitle"]),
    *(
        StyleSpec(f"Heading{level}", "paragraph", f"h{level}", True, ROLE_LABELS[f"h{level}"])
        for level in range(1, 7)
    ),
    StyleSpec("Quote", "paragraph", "quote", True, ROLE_LABELS["quote"]),
    StyleSpec("Code", "paragraph", "code", False, ROLE_LABELS["code"]),
    StyleSpec("CodeChar", "character", "code", None, ROLE_LABELS["code"]),
    StyleSpec("ListParagraph", "paragraph", "list", True, ROLE_LABELS["list"]),
    StyleSpec("ListBullet", "paragraph", "list", True, ROLE_LABELS["list"]),
    StyleSpec("ListNumber", "paragraph", "list", True, ROLE_LABELS["list"]),
    StyleSpec("TableText", "paragraph", "table", True, ROLE_LABELS["table"]),
    StyleSpec("Caption", "paragraph", "caption", True, ROLE_LABELS["caption"]),
    StyleSpec("Hyperlink", "character", "body", None, "پیوند"),
    StyleSpec("Header", "paragraph", "header", True, ROLE_LABELS["header"]),
    StyleSpec("Footer", "paragraph", "footer", True, ROLE_LABELS["footer"]),
    StyleSpec("TableGrid", "table", "body", None, "جدول"),
    StyleSpec("TableNormal", "table", "body", None, "جدول پایه"),
)

STYLE_BY_ID: dict[str, StyleSpec] = {spec.style_id: spec for spec in STYLES}
RTL_PARAGRAPH_STYLES: frozenset[str] = frozenset(
    spec.style_id for spec in STYLES if spec.kind == "paragraph" and spec.rtl
)
LTR_PARAGRAPH_STYLES: frozenset[str] = frozenset(
    spec.style_id for spec in STYLES if spec.kind == "paragraph" and spec.rtl is False
)

# شناسه‌های ثابت numbering.xml
ABSTRACT_BULLET_ID = 0
ABSTRACT_DECIMAL_ID = 1
NUM_BULLET_ID = 1
NUM_DECIMAL_ID = 2
NUMBERING_IDS: frozenset[str] = frozenset({str(NUM_BULLET_ID), str(NUM_DECIMAL_ID)})


def role_for_style(style_id: str) -> str:
    """نقش فونت یک استایل از styleId آن (برای سازگاری با اسناد مرجع)."""
    sid = (style_id or "").strip().lower()
    if sid in ("code", "sourcecode", "htmlpreformatted"):
        return "code"
    if sid.startswith("heading"):
        level = sid[len("heading"):]
        if level.isdigit() and 1 <= int(level) <= 6:
            return f"h{int(level)}"
        return "heading"
    mapping = {
        "title": "title",
        "subtitle": "subtitle",
        "quote": "quote",
        "caption": "caption",
        "header": "header",
        "footer": "footer",
        "tabletext": "table",
    }
    if sid in mapping:
        return mapping[sid]
    if sid.startswith("list"):
        return "list"
    return "body"
