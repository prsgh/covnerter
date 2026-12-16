"""جراحی سطح بستهٔ docx: استایل، شماره‌گذاری، تنظیمات، فونت و متادیتا."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from . import fonts as fonts_mod
from . import stylesheet
from .diagnostics import WarningCode, WarningItem
from .theme import Profile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NSMAP = {"w": W_NS}
SETTINGS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings"
FONT_TABLE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/fontTable"

FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
_FIXED_DATE = "2000-01-01T00:00:00Z"


def _read_entries(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info.filename) for info in archive.infolist()}


def _write_entries(path: Path, entries: dict[str, bytes]) -> None:
    order = ["[Content_Types].xml", "_rels/.rels"]
    names = [name for name in order if name in entries]
    names += sorted(name for name in entries if name not in names)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, entries[name])


def _core_xml(title: str, author: str, date: str, subject: str) -> bytes:
    def text(value: str) -> str:
        return xml_escape(value or "")

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{text(title)}</dc:title>"
        f"<dc:subject>{text(subject)}</dc:subject>"
        f"<dc:creator>{text(author)}</dc:creator>"
        f"<cp:lastModifiedBy>{text(author)}</cp:lastModifiedBy>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{_FIXED_DATE}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{_FIXED_DATE}</dcterms:modified>'
        "<cp:revision>1</cp:revision>"
        "</cp:coreProperties>"
    ).encode()


def _patch_content_types(entries: dict[str, bytes], *, fonts: bool) -> None:
    raw = entries["[Content_Types].xml"].decode("utf-8")
    if fonts and 'Extension="odttf"' not in raw:
        raw = raw.replace(
            "<Types",
            '<Types',  # بدون تغییر، فقط برای خوانایی
        )
        raw = re.sub(
            r"(<Types[^>]*>)",
            r'\1<Default Extension="odttf" ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont"/>',
            raw,
            count=1,
        )
    if "/word/numbering.xml" not in raw:
        raw = raw.replace(
            "</Types>",
            '<Override PartName="/word/numbering.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
            "</Types>",
        )
    entries["[Content_Types].xml"] = raw.encode("utf-8")


def _ensure_relationship(entries: dict[str, bytes], rel_path: str, rel_type: str, target: str) -> None:
    if rel_path in entries:
        raw = entries[rel_path].decode("utf-8")
    else:
        raw = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            "</Relationships>"
        )
    if rel_type not in raw:
        ids = {int(match) for match in re.findall(r'Id="rId(\d+)"', raw)}
        new_id = f"rId{max(ids, default=0) + 1}"
        raw = raw.replace(
            "</Relationships>",
            f'<Relationship Id="{new_id}" Type="{rel_type}" Target="{target}"/></Relationships>',
        )
    entries[rel_path] = raw.encode("utf-8")


def _embed_fonts(
    entries: dict[str, bytes],
    profile: Profile,
    warnings: list[str],
    warning_items: list[WarningItem] | None = None,
) -> bool:
    """پارت‌های فونت را با مبهم‌سازی OOXML اضافه می‌کند."""
    if fonts_mod.FONT_FAMILY not in profile.font_families():
        # سند از فونت وزیرمتن استفاده نمی‌کند؛ جاسازی آن فقط حجم اضافه است.
        return False
    variants = [variant for variant in ("Regular", "Bold") if variant in fonts_mod.DEFAULT_VARIANTS]
    files = fonts_mod.ensure_fonts(variants, warnings=warnings, warning_items=warning_items, quiet=True)
    if not files or "Regular" not in files:
        return False

    font_key = fonts_mod.new_font_key()
    embedded: dict[str, str] = {}
    for variant, path in files.items():
        if variant not in fonts_mod.FONT_PART_NAMES:
            continue
        data = path.read_bytes()
        if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            message = f"فونت {variant} معتبر نیست و جاسازی نشد."
            warnings.append(message)
            if warning_items is not None:
                warning_items.append(WarningItem(WarningCode.FONT_INVALID, message))
            continue
        entries[fonts_mod.FONT_PART_NAMES[variant]] = fonts_mod.obfuscate(data, font_key)
        embedded[variant] = font_key

    if not embedded:
        return False
    entries["word/fontTable.xml"] = fonts_mod.build_font_table(
        fonts_mod.FONT_FAMILY, embedded, others=profile.font_families()
    ).encode("utf-8")
    entries["word/_rels/fontTable.xml.rels"] = fonts_mod.build_font_table_rels(embedded).encode("utf-8")
    _ensure_relationship(
        entries,
        "word/_rels/document.xml.rels",
        FONT_TABLE_REL,
        "fontTable.xml",
    )
    return True


def finalize(
    path: Path,
    *,
    profile: Profile,
    title: str = "",
    author: str = "",
    subject: str = "",
    embed_fonts: bool = True,
    update_fields: bool = False,
    reference: bool = False,
    warnings: list[str] | None = None,
    warning_items: list[WarningItem] | None = None,
) -> dict:
    """پارت‌های پشتیبان سند را بازنویسی می‌کند و بسته را معین می‌سازد."""
    warnings = warnings if warnings is not None else []
    path = Path(path)
    entries = _read_entries(path)

    if reference:
        entries["word/styles.xml"] = stylesheet.patch_styles_rtl(
            entries.get("word/styles.xml", b""), profile
        )
    else:
        entries["word/styles.xml"] = stylesheet.build_styles(profile).encode("utf-8")

    entries["word/numbering.xml"] = stylesheet.build_numbering(profile).encode("utf-8")
    _ensure_relationship(entries, "word/_rels/document.xml.rels", SETTINGS_REL, "settings.xml")

    embedded_ok = False
    if embed_fonts and profile.get("fonts.embed.enabled", True):
        embedded_ok = _embed_fonts(entries, profile, warnings, warning_items)
    if not embedded_ok:
        entries["word/fontTable.xml"] = fonts_mod.build_font_table(
            profile.persian_font, {}, others=profile.font_families()
        ).encode("utf-8")
        entries.pop("word/_rels/fontTable.xml.rels", None)

    entries["word/settings.xml"] = stylesheet.build_settings(
        profile, embed_fonts=embedded_ok, update_fields=update_fields
    ).encode("utf-8")
    entries["docProps/core.xml"] = _core_xml(title, author, _FIXED_DATE, subject)
    _patch_content_types(entries, fonts=embedded_ok)

    _write_entries(path, entries)
    return {"embedded_fonts": embedded_ok, "parts": len(entries)}


def is_open_in_word(path: Path) -> bool:
    """آیا فایل هم‌اکنون توسط برنامهٔ دیگری قفل شده است؟"""
    lock = Path(path).with_name("~$" + Path(path).name)
    return lock.exists()
