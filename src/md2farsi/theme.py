"""بارگذاری، اعتبارسنجی و ادغام پروفایل‌های TOML."""

from __future__ import annotations

import copy
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

# نقش‌ها از رجیستری مرکزی استایل می‌آیند؛ این‌جا فقط برای سازگاری import می‌شوند.
from .style_registry import FONT_ROLES as FONT_ROLES
from .style_registry import HEADING_ROLES as HEADING_ROLES

PACKAGE_ROOT = Path(__file__).resolve().parent

# خروجی اجرایی (PyInstaller): منابع داخل exe و داده‌های نوشتنی کنار سیستم
FROZEN = bool(getattr(sys, "frozen", False))


def _resource_root() -> Path:
    """ریشهٔ منابع فقط‌خواندنی (پروفایل‌ها، فونت، ابزارها).

    ترتیب: متغیر محیطی ``MD2FARSI_RESOURCE_ROOT``، حالت frozen، ساختار
    مخزن، سپس پوشهٔ جاری. در Docker مقدار ``/app`` تنظیم می‌شود.
    """
    env_root = os.environ.get("MD2FARSI_RESOURCE_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    if FROZEN:
        bundled = getattr(sys, "_MEIPASS", None)
        if bundled:
            return Path(bundled)
        return Path(sys.executable).resolve().parent
    repo = PACKAGE_ROOT.parent.parent
    if (repo / "profiles").is_dir() or (repo / "assets").is_dir():
        return repo
    cwd = Path.cwd()
    if (cwd / "profiles").is_dir() or (cwd / "assets").is_dir():
        return cwd
    return repo


def _data_root() -> Path:
    """ریشهٔ نوشتنی (کش فونت، فایل‌های موقت رابط وب)."""
    if not FROZEN:
        return _resource_root()
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "md2farsi"
    return Path.home() / ".md2farsi"


RESOURCE_ROOT = _resource_root()
DATA_ROOT = _data_root()
PROJECT_ROOT = DATA_ROOT  # سازگاری با مسیرهای قدیمی
PROFILES_DIR = RESOURCE_ROOT / "profiles"
USER_PROFILES_DIR = DATA_ROOT / "profiles"

DEFAULTS: dict[str, Any] = {
    "meta": {"name": "default", "description": ""},
    "page": {
        "size": "A4",
        "margins_cm": [2.5, 2.5, 2.5, 2.5],  # بالا، راست، پایین، چپ
    },
    "fonts": {
        "persian": "Vazirmatn",
        "latin": "Times New Roman",
        "mono": "Cascadia Mono",
        "size": 11.5,
        "line": 1.5,
        "styles": {},
        "embed": {"enabled": True, "variants": ["Regular", "Bold"]},
    },
    "paragraph": {
        "align": "justify",
        "space_after": 6,
        "space_before": 0,
        "first_line_indent": 0.0,
        "overflow_punct": True,
    },
    "numerals": {"digits": "persian"},
    "normalize": {
        "canonical": True,
        "zwnj": "safe",
        "digits": "persian",
        "quotes": "guillemets",
    },
    "headings": {
        "h1": {"size": 18, "bold": True, "color": "#1F3864", "before": 18, "after": 8},
        "h2": {"size": 15.5, "bold": True, "color": "#2E5496", "before": 14, "after": 6},
        "h3": {"size": 13.5, "bold": True, "color": "#1F3864", "before": 12, "after": 4},
        "h4": {"size": 12.5, "bold": True, "color": "#333333", "before": 10, "after": 4},
        "h5": {"size": 12.0, "bold": True, "color": "#333333", "before": 8, "after": 2},
        "h6": {"size": 11.5, "bold": True, "color": "#555555", "before": 6, "after": 2},
    },
    "cover": {"enabled": False},
    "toc": {"enabled": False, "depth": 3, "title": "فهرست مطالب"},
    "table": {"header_fill": "E8EEF7", "border_color": "A6B4C8"},
    "code": {"fill": "F4F5F7"},
}

_VALID_DIGITS = {"persian", "latn"}
_VALID_ZWNJ = {"off", "safe", "full"}
_VALID_ALIGN = {"justify", "right", "left"}


class ProfileError(ValueError):
    pass


def _deep_merge(base: dict, overlay: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


class Profile:
    def __init__(self, data: dict[str, Any], *, name: str = "default", source: Path | None = None):
        self.data = data
        self.name = name
        self.source = source

    def get(self, path: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    # میان‌برهای پرکاربرد
    @property
    def persian_font(self) -> str:
        return str(self.get("fonts.persian", "Vazirmatn"))

    @property
    def latin_font(self) -> str:
        return str(self.get("fonts.latin", "Times New Roman"))

    @property
    def mono_font(self) -> str:
        return str(self.get("fonts.mono", "Cascadia Mono"))

    @property
    def body_size(self) -> float:
        return float(self.get("fonts.size", 11.5))

    @property
    def line_spacing(self) -> float:
        return float(self.get("fonts.line", 1.5))

    def style_font(self, role: str) -> str:
        """فونت یک نقش (استایل) را برمی‌گرداند.

        ترتیب: [fonts.styles.<role>] ← [fonts.styles.heading] (فقط تیترها)
        ← نقش پیش‌فرض (code: mono، بقیه: persian).
        """
        role = role.strip().lower()
        mapping = self.get("fonts.styles", {})
        if isinstance(mapping, dict):
            for key in (role, "heading" if role in HEADING_ROLES else None):
                if not key:
                    continue
                value = mapping.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        if role == "code":
            return self.mono_font
        return self.persian_font

    def style_fonts(self) -> dict[str, str]:
        """نگاشت نقش ← فونت، برای نمایش و ساخت استایل‌ها."""
        return {role: self.style_font(role) for role in FONT_ROLES}

    def font_families(self) -> list[str]:
        """همهٔ خانواده‌های فونتِ استفاده‌شده، بدون تکرار."""
        names: list[str] = []
        for font in list(self.style_fonts().values()) + [self.latin_font]:
            if font and font not in names:
                names.append(font)
        return names

    def heading(self, level: int) -> dict[str, Any]:
        key = f"h{max(1, min(6, level))}"
        return dict(self.get("headings." + key, DEFAULTS["headings"][key]))

    def validate(self) -> None:
        digits = self.get("numerals.digits", "persian")
        if digits not in _VALID_DIGITS:
            raise ProfileError(f"numerals.digits نامعتبر است: {digits!r} (persian|latn)")
        zwnj = self.get("normalize.zwnj", "safe")
        if zwnj not in _VALID_ZWNJ:
            raise ProfileError(f"normalize.zwnj نامعتبر است: {zwnj!r} (off|safe|full)")
        align = self.get("paragraph.align", "justify")
        if align not in _VALID_ALIGN:
            raise ProfileError(f"paragraph.align نامعتبر است: {align!r} (justify|right|left)")
        margins = self.get("page.margins_cm", [2.5] * 4)
        if not isinstance(margins, list) or len(margins) != 4:
            raise ProfileError("page.margins_cm باید چهار عدد باشد: [بالا، راست، پایین، چپ]")
        try:
            [float(item) for item in margins]
        except (TypeError, ValueError) as exc:
            raise ProfileError("page.margins_cm باید عددی باشد") from exc
        styles = self.get("fonts.styles", {})
        if styles is not None and not isinstance(styles, dict):
            raise ProfileError("fonts.styles باید جدول باشد: [fonts.styles]")
        for key, value in (styles or {}).items():
            if key not in FONT_ROLES:
                raise ProfileError(
                    f"نقش نامعتبر در fonts.styles: {key!r} (مجاز: {', '.join(FONT_ROLES)})"
                )
            if not isinstance(value, str) or not value.strip():
                raise ProfileError(f"fonts.styles.{key} باید نام فونت باشد")
        if self.get("page.size") not in ("A4", "A5", "Letter"):
            raise ProfileError("page.size فقط A4، A5 یا Letter است")


def default_profile() -> Profile:
    return Profile(copy.deepcopy(DEFAULTS), name="default")


def profile_dirs() -> tuple[Path, ...]:
    """پوشه‌های جست‌وجوی پروفایل: آماده، کاربر (پنل) و پوشهٔ جاری."""
    return (PROFILES_DIR, USER_PROFILES_DIR, Path.cwd() / "profiles")


def available_profiles() -> list[str]:
    names: set[str] = set()
    for base in profile_dirs():
        if base.is_dir():
            names.update(path.stem for path in base.glob("*.toml"))
    return sorted(names)


def apply_overrides(profile: Profile, overlay: dict) -> Profile:
    """پروفایل را با جدول تنظیمات دیگری (مثلاً از پنل) ادغام می‌کند."""
    if not overlay:
        return profile
    data = _deep_merge(profile.data, overlay)
    merged = Profile(data, name=profile.name, source=profile.source)
    merged.validate()
    return merged


def _toml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_scalar(item) for item in value) + "]"
    raise ProfileError(f"مقدار قابل نوشتن در TOML نیست: {value!r}")


def toml_dump(data: dict, *, prefix: str = "") -> str:
    """نوشتن یک جدول تودرتو به TOML (کلیدهای ساده، سپس جدول‌ها)."""
    blocks: list[str] = []
    scalars = [(key, value) for key, value in data.items() if not isinstance(value, dict)]
    tables = [(key, value) for key, value in data.items() if isinstance(value, dict)]
    if scalars:
        blocks.append("\n".join(f"{key} = {_toml_scalar(value)}" for key, value in scalars))
    for key, value in tables:
        inner = toml_dump(value, prefix=f"{prefix}{key}.")
        blocks.append(f"[{prefix}{key}]\n{inner}".rstrip())
    return "\n\n".join(part for part in blocks if part) + "\n"


def save_profile(name: str, overlay: dict, *, base: Profile | None = None) -> Path:
    """یک پروفایل کامل از تنظیمات پنل می‌سازد و در پوشهٔ کاربر می‌نویسد."""
    source = base or default_profile()
    data = _deep_merge(source.data, overlay)
    slug = re.sub(r"[^\w-]+", "-", str(name or "").strip().lower()).strip("-_")[:40]
    slug = slug or "panel"
    data.setdefault("meta", {})["name"] = slug
    candidate = Profile(copy.deepcopy(data), name=slug)
    candidate.validate()
    target = USER_PROFILES_DIR / f"{slug}.toml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(toml_dump(data), encoding="utf-8")
    return target


def load_profile(name_or_path: str | Path | None = None) -> Profile:
    """پروفایل را از نام آماده، مسیر فایل یا مقدار پیش‌فرض می‌خواند."""
    if name_or_path in (None, "", "default"):
        candidate = PROFILES_DIR / "default.toml"
        if candidate.is_file():
            return _load_file(candidate)
        return default_profile()

    path = Path(name_or_path)
    if path.suffix == ".toml" or path.is_file():
        if not path.is_file():
            raise ProfileError(f"فایل پروفایل پیدا نشد: {path}")
        return _load_file(path)

    for base in (PROFILES_DIR, USER_PROFILES_DIR, Path.cwd() / "profiles"):
        candidate = base / f"{path}.toml"
        if candidate.is_file():
            return _load_file(candidate)
    raise ProfileError(
        f"پروفایل «{path}» پیدا نشد. پروفایل‌های آماده: {', '.join(available_profiles()) or '—'}"
    )


def _load_file(path: Path) -> Profile:
    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise ProfileError(f"پروفایل نامعتبر است ({path.name}): {exc}") from exc
    data = _deep_merge(DEFAULTS, raw)
    name = str(data.get("meta", {}).get("name") or path.stem)
    profile = Profile(data, name=name, source=path)
    profile.validate()
    return profile


PROFILE_TEMPLATE = """\
# پروفایل سفارشی md2farsi — با `md2farsi profiles init-profile my.toml` بسازید

[meta]
name = "my"
description = "پروفایل اختصاصی من"

[page]
size = "A4"
margins_cm = [2.5, 2.5, 2.5, 2.5]

[fonts]
persian = "Vazirmatn"
latin = "Times New Roman"
mono = "Cascadia Mono"
size = 11.5
line = 1.5

# فونت هر استایل را جدا تعیین کنید. هر کلیدی که نباشد، persian را می‌گیرد.
# نقش‌های مجاز: body, title, subtitle, heading, h1..h6, quote, code,
#              caption, table, list, header, footer
[fonts.styles]
body = "Vazirmatn"
heading = "Vazirmatn"
quote = "Vazirmatn"
table = "Vazirmatn"
caption = "Vazirmatn"

[fonts.embed]
enabled = true
variants = ["Regular", "Bold"]

[paragraph]
align = "justify"
space_after = 6
first_line_indent = 0.0
overflow_punct = true

[numerals]
digits = "persian"

[normalize]
canonical = true
zwnj = "safe"
digits = "persian"
quotes = "guillemets"

[headings.h1]
size = 18
bold = true
color = "#1F3864"
before = 18
after = 8

[cover]
enabled = false

[toc]
enabled = false
"""


def write_default_profile(target: Path) -> Path:
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(PROFILE_TEMPLATE, encoding="utf-8")
    return target
