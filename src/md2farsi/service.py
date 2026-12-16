"""لایهٔ کاربرد: پیش‌نمایش و تبدیل بدون حالت ماندگار برای همهٔ پوسته‌ها."""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .diagnostics import WarningItem
from .md_parse import parse_markdown
from .options import ConvertOptions
from .preview import render_html
from .style_registry import FONT_ROLES
from .style_registry import ROLE_LABELS as STYLE_ROLE_LABELS
from .theme import (
    PROFILES_DIR,
    Profile,
    apply_overrides,
    available_profiles,
    load_profile,
)

if TYPE_CHECKING:
    from . import ConversionResult


@dataclass(frozen=True)
class ConversionOutput:
    """خروجی در حافظهٔ یک تبدیل؛ هیچ فایلی روی دیسک باقی نمی‌ماند."""

    data: bytes
    result: ConversionResult

    @property
    def warnings(self) -> list[str]:
        return list(self.result.warnings)

    @property
    def warning_items(self) -> list[WarningItem]:
        return list(self.result.warning_items)

    @property
    def report(self) -> dict[str, Any]:
        return dict(self.result.report)


def settings_overlay(raw: object) -> dict[str, Any]:
    """تنظیمات پنل را به جدول پروفایل (فقط fonts) تبدیل می‌کند."""
    if not isinstance(raw, dict):
        return {}
    fonts: dict[str, Any] = {}
    persian = raw.get("persian")
    if isinstance(persian, str) and persian.strip():
        fonts["persian"] = persian.strip()[:80]
    for key, low, high in (("size", 6.0, 30.0), ("line", 1.0, 3.0)):
        raw_value = raw.get(key)
        if raw_value is None:
            continue
        try:
            value = round(float(raw_value), 2)
        except (TypeError, ValueError):
            continue
        if low <= value <= high:
            fonts[key] = value
    styles = raw.get("styles")
    if isinstance(styles, dict):
        clean = {
            str(role).strip().lower(): str(font).strip()[:80]
            for role, font in styles.items()
            if isinstance(font, str) and font.strip()
        }
        if clean:
            fonts["styles"] = clean
    return {"fonts": fonts} if fonts else {}


def profile_settings(profile: Profile) -> dict[str, Any]:
    explicit = profile.get("fonts.styles", {}) or {}
    if not isinstance(explicit, dict):
        explicit = {}
    return {
        "persian": profile.persian_font,
        "size": profile.body_size,
        "line": profile.line_spacing,
        "styles": {role: str(explicit[role]) for role in FONT_ROLES if role in explicit},
        "resolved": profile.style_fonts(),
        "labels": dict(STYLE_ROLE_LABELS),
        "roles": list(FONT_ROLES),
    }


def list_profiles(*, include_user: bool = True) -> list[str]:
    """نام پروفایل‌های قابل انتخاب؛ در وب فقط پروفایل‌های همراه."""
    if include_user:
        return available_profiles() or ["default"]
    names = sorted(path.stem for path in PROFILES_DIR.glob("*.toml")) if PROFILES_DIR.is_dir() else []
    return names or ["default"]


def resolve_profile(
    profile: str | Path | Profile = "default",
    settings: Mapping[str, Any] | None = None,
) -> Profile:
    """پروفایل را بار می‌کند و در صورت وجود تنظیمات پنل، آن را اعمال می‌کند."""
    if isinstance(profile, Profile):
        base = profile
    else:
        base = load_profile(profile)
    if not settings:
        return base
    return apply_overrides(base, settings_overlay(dict(settings)))


def build_state(
    profile_name: str = "default",
    *,
    fonts: Sequence[str] = (),
    include_user_profiles: bool = True,
) -> dict[str, Any]:
    """وضعیت اولیهٔ رابط: پروفایل‌ها، فونت‌ها و تنظیمات پروفایل انتخاب‌شده."""
    profile = load_profile(profile_name)
    return {
        "profiles": list_profiles(include_user=include_user_profiles),
        "fonts": list(fonts),
        "settings": profile_settings(profile),
        "name": profile.name,
    }


def report_header(result: Any, *, max_warnings: int | None = None) -> str:
    """گزارش کوتاه تبدیل برای هدر HTTP؛ فقط ASCII تا هدر latin-1 امن باشد."""
    warnings = list(getattr(result, "warnings", []) or [])
    if max_warnings is not None:
        warnings = warnings[: max(0, max_warnings)]
    report = getattr(result, "report", {}) or {}
    return json.dumps(
        {
            "warnings": warnings,
            "report": report.get("blocks", {}),
            "normalize": report.get("normalize", {}),
            "embedded_fonts": report.get("embedded_fonts", False),
        },
        ensure_ascii=True,
    )


def safe_filename(name: object, default: str = "document.md") -> str:
    """نام فایل دانلودی امن (بدون مسیر و نویسه‌های کنترلی)."""
    raw = name if isinstance(name, str) else default
    cleaned = "".join(ch for ch in raw if ch.isalnum() or ch in "._- ").strip()
    cleaned = cleaned.replace(" ", "_")[:80]
    return cleaned or default


def render_preview(
    markdown_text: str,
    *,
    profile: str | Path | Profile = "default",
    settings: Mapping[str, Any] | None = None,
) -> str:
    """پیش‌نمایش HTML امن از مارک‌داون می‌سازد."""
    if not isinstance(markdown_text, str):
        raise ValueError("متن ورودی باید رشته باشد.")
    profile_obj = resolve_profile(profile, settings)
    document = parse_markdown(markdown_text)
    return render_html(document, profile_obj)


def convert_to_bytes(
    markdown_text: str,
    *,
    profile: str | Path | Profile = "default",
    settings: Mapping[str, Any] | None = None,
    options: ConvertOptions | Mapping[str, Any] | None = None,
    reference_docx: str | Path | None = None,
) -> ConversionOutput:
    """تبدیل کامل در پوشهٔ موقت اختصاصی همین درخواست؛ پاک‌سازی در finally."""
    if not isinstance(markdown_text, str):
        raise ValueError("متن ورودی باید رشته باشد.")
    from . import convert_text

    profile_obj = resolve_profile(profile, settings)
    temp_dir = Path(tempfile.mkdtemp(prefix="md2farsi-"))
    try:
        target = temp_dir / "out.docx"
        result = convert_text(
            markdown_text,
            target,
            profile=profile_obj,
            reference_docx=reference_docx,
            options=options,
            base_dir=temp_dir,
        )
        if not target.is_file():
            raise RuntimeError("تبدیل خروجی‌ای تولید نکرد.")
        data = target.read_bytes()
        return ConversionOutput(data=data, result=result)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
