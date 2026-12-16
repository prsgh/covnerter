"""گزینه‌های تایپ‌دار تبدیل؛ تنها مرجع نام و پیش‌فرض گزینه‌ها."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

_DIGITS = ("persian", "latn")
_ZWNJ = ("off", "safe", "full")
_BOOL_FIELDS = (
    "embed_fonts",
    "cover",
    "toc",
    "verify",
    "restrict_assets",
)


@dataclass(frozen=True, slots=True)
class ConvertOptions:
    """گزینه‌های یک تبدیل.

    ``digits`` و ``zwnj`` اگر ``None`` باشند از پروفایل خوانده می‌شوند.
    ``restrict_assets`` فقط در وب/سرویس فعال می‌شود و مسیر تصویرها را به
    پوشهٔ پایه محدود می‌کند.
    """

    embed_fonts: bool = True
    digits: str | None = None
    zwnj: str | None = None
    cover: bool = False
    toc: bool = False
    verify: bool = False
    restrict_assets: bool = False

    def __post_init__(self) -> None:
        for name in _BOOL_FIELDS:
            value = getattr(self, name)
            if not isinstance(value, bool):
                raise ValueError(f"گزینهٔ {name} باید true یا false باشد.")
        if self.digits is not None and self.digits not in _DIGITS:
            raise ValueError(f"مقدار digits نامعتبر است: {self.digits!r}؛ مجاز: {', '.join(_DIGITS)}")
        if self.zwnj is not None and self.zwnj not in _ZWNJ:
            raise ValueError(f"مقدار zwnj نامعتبر است: {self.zwnj!r}؛ مجاز: {', '.join(_ZWNJ)}")

    @classmethod
    def from_mapping(cls, options: ConvertOptions | Mapping[str, Any] | None) -> ConvertOptions:
        """دیکشنری قدیمی یا نمونهٔ همین کلاس را به گزینه‌های معتبر تبدیل می‌کند."""
        if options is None:
            return cls()
        if isinstance(options, cls):
            return options
        if not isinstance(options, Mapping):
            raise ValueError("گزینه‌های تبدیل باید دیکشنری باشند.")
        allowed = {item.name for item in fields(cls)}
        unknown = sorted(set(options) - allowed)
        if unknown:
            raise ValueError(
                "گزینهٔ ناشناخته: " + "، ".join(str(key) for key in unknown)
                + "؛ گزینه‌های مجاز: " + "، ".join(sorted(allowed))
            )
        return cls(**dict(options))

    def to_mapping(self) -> dict[str, Any]:
        """نمایش دیکشنری سازگار با کدهای قدیمی."""
        return {item.name: getattr(self, item.name) for item in fields(self)}
