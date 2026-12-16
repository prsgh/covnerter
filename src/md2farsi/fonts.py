"""دریافت، کش و جاسازی فونت وزیرمتن در بستهٔ docx."""

from __future__ import annotations

import struct
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

FONT_VERSION = "33.0.3"
FONT_FAMILY = "Vazirmatn"
BASE_URLS = (
    f"https://cdn.jsdelivr.net/npm/vazirmatn@{FONT_VERSION}/fonts/ttf/{FONT_FAMILY}-{{variant}}.ttf",
    "https://raw.githubusercontent.com/rastikerdar/vazirmatn/master/fonts/ttf/"
    f"{FONT_FAMILY}-{{variant}}.ttf",
)
DEFAULT_VARIANTS = ("Regular", "Bold", "Medium", "SemiBold")

# جای‌گذاری فونت در بسته
FONT_PART_NAMES = {
    "Regular": "word/fonts/font1.odttf",
    "Bold": "word/fonts/font2.odttf",
    "Italic": "word/fonts/font3.odttf",
    "BoldItalic": "word/fonts/font4.odttf",
}
FONT_REL_IDS = {
    "Regular": "rId1",
    "Bold": "rId2",
    "Italic": "rId3",
    "BoldItalic": "rId4",
}
FONT_EMBED_TAGS = {
    "Regular": "embedRegular",
    "Bold": "embedBold",
    "Italic": "embedItalic",
    "BoldItalic": "embedBoldItalic",
}


@dataclass
class FontFiles:
    family: str
    files: dict[str, Path]


def font_source_dirs() -> list[Path]:
    """پوشه‌های جست‌وجوی فونت: کش نوشتنی، سپس منابع بسته (داخل exe)."""
    from .theme import DATA_ROOT, RESOURCE_ROOT

    dirs = [DATA_ROOT / "assets" / "fonts", RESOURCE_ROOT / "assets" / "fonts"]
    unique: list[Path] = []
    for item in dirs:
        if item not in unique:
            unique.append(item)
    return unique


def font_cache_dir() -> Path:
    """پوشهٔ نوشتنی کش فونت."""
    return font_source_dirs()[0]


def find_font(name: str) -> Path | None:
    """فایل فونت با نام داده‌شده در کش یا منابع بسته."""
    for base in font_source_dirs():
        candidate = base / name
        if candidate.is_file() and candidate.stat().st_size > 20000:
            return candidate
    return None


def _signature_ok(data: bytes) -> bool:
    return data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def _fs_type(data: bytes) -> int | None:
    """مقدار fsType از جدول OS/2 برای بررسی مجوز جاسازی."""
    try:
        num_tables = struct.unpack(">H", data[4:6])[0]
        offset = 12
        for _ in range(num_tables):
            tag = data[offset:offset + 4]
            table_offset = struct.unpack(">I", data[offset + 8:offset + 12])[0]
            if tag == b"OS/2":
                return struct.unpack(">H", data[table_offset + 8:table_offset + 10])[0]
            offset += 16
    except (struct.error, IndexError):
        return None
    return None


def _download(variant: str, timeout: int = 45) -> bytes:
    errors: list[str] = []
    for template in BASE_URLS:
        url = template.format(variant=variant)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "md2farsi/1.0"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = response.read()
            if len(data) > 20000 and _signature_ok(data):
                return data
            errors.append(f"{url}: پاسخ نامعتبر ({len(data)} بایت)")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            errors.append(f"{url}: {exc}")
    raise RuntimeError("; ".join(errors))


def fetch_fonts(variants=DEFAULT_VARIANTS, *, quiet: bool = False) -> FontFiles:
    """فونت‌ها را در ``assets/fonts`` کش می‌کند؛ در صورت شکست خطا می‌دهد."""
    cache = font_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    for variant in variants:
        name = f"{FONT_FAMILY}-{variant}.ttf"
        existing = find_font(name)
        if existing is not None and _signature_ok(existing.read_bytes()):
            files[variant] = existing
            continue
        data = _download(variant)
        fs_type = _fs_type(data)
        if fs_type is not None and fs_type & 0x0002:
            raise RuntimeError(f"فونت {variant} اجازهٔ جاسازی نمی‌دهد (fsType={fs_type})")
        target = cache / name
        target.write_bytes(data)
        if not quiet:
            print(f"فونت دریافت شد: {target.name} ({len(data) // 1024} KB)")
        files[variant] = target
    return FontFiles(family=FONT_FAMILY, files=files)


def local_fonts(variants=DEFAULT_VARIANTS) -> FontFiles | None:
    """فونت‌های در دسترس را بدون شبکه برمی‌گرداند (اگر کامل باشند)."""
    files: dict[str, Path] = {}
    for variant in variants:
        target = find_font(f"{FONT_FAMILY}-{variant}.ttf")
        if target is not None:
            files[variant] = target
    if "Regular" not in files:
        return None
    return FontFiles(family=FONT_FAMILY, files=files)


def ensure_fonts(
    variants=DEFAULT_VARIANTS, *, warnings: list[str] | None = None, quiet: bool = False
) -> dict[str, Path]:
    """فونت‌های لازم را از کش یا شبکه فراهم می‌کند؛ شکست شبکه ⇒ هشدار.

    خروجی: نگاشت variant → مسیر فایل". """
    cache = font_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    cached = local_fonts(DEFAULT_VARIANTS)
    if cached:
        files.update(cached.files)
    for variant in variants:
        if variant in files:
            continue
        name = f"{FONT_FAMILY}-{variant}.ttf"
        existing = find_font(name)
        if existing is not None:
            files[variant] = existing
            continue
        target = cache / name
        try:
            data = _download(variant)
        except RuntimeError as exc:
            if warnings is not None:
                warnings.append(
                    "دریافت فونت ناموفق بود؛ تبدیل با فونت موجود ادامه یافت ("
                    + str(exc).split(":")[0]
                    + ")"
                )
            continue
        fs_type = _fs_type(data)
        if fs_type is not None and fs_type & 0x0002:
            if warnings is not None:
                warnings.append(f"فونت {variant} اجازهٔ جاسازی نمی‌دهد و نادیده گرفته شد.")
            continue
        target.write_bytes(data)
        files[variant] = target
        if not quiet:
            print(f"فونت دریافت شد: {target.name}")
    return files


def obfuscate(data: bytes, guid: str) -> bytes:
    """مبهم‌سازی استاندارد OOXML: XOR ۳۲ بایت اول با کلید GUID."""
    key = bytes.fromhex(guid.strip("{}").replace("-", ""))
    out = bytearray(data)
    for index in range(min(32, len(out))):
        out[index] ^= key[15 - (index % 16)]
    return bytes(out)


def deobfuscate(data: bytes, guid: str) -> bytes:
    return obfuscate(data, guid)  # XOR خودمعکوس است


def new_font_key() -> str:
    """کلید معین فونت (بدون تصادف) تا خروجی deterministic بماند."""
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "md2farsi/vazirmatn")).upper() + "}"


def build_font_table(
    family: str, embedded: dict[str, str], *, others: tuple[str, ...] | list[str] = ()
) -> str:
    """fontTable.xml با ارجاع به فونت‌های جاسازی‌شده.

    ``embedded``: نگاشت variant → fontKey. ``others``: فونت‌های دیگری که سند
    به کار می‌برد و باید در جدول فونت ثبت شوند.
    """
    names = [family]
    for name in list(others) + ["Times New Roman", "Cascadia Mono", "Segoe UI Symbol"]:
        if name and name not in names:
            names.append(name)
    entries = [(name, name, embedded if name == family else {}) for name in names]
    fonts_xml: list[str] = []
    for _name, display, keys in entries:
        parts = [f'<w:font w:name="{display}">']
        parts.append('<w:charset w:val="00"/><w:family w:val="swiss"/><w:pitch w:val="variable"/>')
        for variant, key in keys.items():
            tag = FONT_EMBED_TAGS[variant]
            rel_id = FONT_REL_IDS[variant]
            parts.append(f'<w:{tag} r:id="{rel_id}" w:fontKey="{key}"/>')
        parts.append("</w:font>")
        fonts_xml.append("".join(parts))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:fonts xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        + "".join(fonts_xml)
        + "</w:fonts>"
    )


def build_font_table_rels(variants) -> str:
    rels = []
    for variant in variants:
        if variant not in FONT_PART_NAMES:
            continue
        rels.append(
            f'<Relationship Id="{FONT_REL_IDS[variant]}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font" '
            f'Target="fonts/{Path(FONT_PART_NAMES[variant]).name}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(rels)
        + "</Relationships>"
    )
