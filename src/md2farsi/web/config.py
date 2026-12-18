"""تنظیمات لایهٔ وب از متغیرهای محیطی با پیش‌فرض‌های محافظه‌کارانه."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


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
    # نگه‌داری ورودی/خروجی برای پاسخگویی قانونی؛ None یعنی پوشهٔ موقت موقت هر اجرا.
    data_dir: Path | None = None
    retention_days: int = 7
    # خالی یعنی پنل ادمین غیرفعال است (پیش‌فرض امن).
    admin_token: str = ""
    # چند ثانیه برای گرفتن جای خالی صف تبدیل صبر شود.
    queue_timeout_seconds: int = 15
    # پروکسی‌های مطمئن (IP یا CIDR، جداشده با ویرگول) که هدر X-Forwarded-For آن‌ها پذیرفته می‌شود.
    trusted_proxies: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> WebSettings:
        raw_dir = os.environ.get("MD2FARSI_DATA_DIR", "").strip()
        raw_token = os.environ.get("MD2FARSI_ADMIN_TOKEN", "").strip()
        return cls(
            max_body_bytes=_env_int("MD2FARSI_MAX_BODY_BYTES", cls.max_body_bytes, minimum=1024),
            max_chars=_env_int("MD2FARSI_MAX_CHARS", cls.max_chars, minimum=100),
            rate_limit_per_min=_env_int("MD2FARSI_RATE_LIMIT_PER_MIN", cls.rate_limit_per_min, minimum=1),
            max_concurrency=_env_int("MD2FARSI_MAX_CONCURRENCY", cls.max_concurrency, minimum=1, maximum=32),
            data_dir=Path(raw_dir) if raw_dir else None,
            retention_days=_env_int("MD2FARSI_RETENTION_DAYS", cls.retention_days, minimum=1, maximum=30),
            admin_token=raw_token,
            queue_timeout_seconds=_env_int(
                "MD2FARSI_QUEUE_TIMEOUT_SECONDS", cls.queue_timeout_seconds, minimum=0, maximum=120
            ),
            trusted_proxies=tuple(
                part.strip()
                for part in os.environ.get("MD2FARSI_TRUSTED_PROXIES", "").split(",")
                if part.strip()
            ),
        )
