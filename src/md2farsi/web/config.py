"""تنظیمات لایهٔ وب از متغیرهای محیطی با پیش‌فرض‌های محافظه‌کارانه."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_int(name: str, default: int, *, minimum: int, maximum: int | None = None) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    if value < minimum:
        return default
    if maximum is not None and value > maximum:
        return maximum
    return value


@dataclass(frozen=True)
class WebSettings:
    """محدودیت‌های MVP؛ در حافظه و مخصوص همین نمونهٔ اجرایی."""

    max_body_bytes: int = 2_000_000
    max_chars: int = 300_000
    rate_limit_per_min: int = 120
    max_concurrency: int = 2

    @classmethod
    def from_env(cls) -> WebSettings:
        return cls(
            max_body_bytes=_env_int("MD2FARSI_MAX_BODY_BYTES", cls.max_body_bytes, minimum=1024),
            max_chars=_env_int("MD2FARSI_MAX_CHARS", cls.max_chars, minimum=100),
            rate_limit_per_min=_env_int("MD2FARSI_RATE_LIMIT_PER_MIN", cls.rate_limit_per_min, minimum=1),
            max_concurrency=_env_int("MD2FARSI_MAX_CONCURRENCY", cls.max_concurrency, minimum=1, maximum=32),
        )
