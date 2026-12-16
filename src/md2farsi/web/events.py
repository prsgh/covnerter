"""رویدادهای گمنام قیف: فقط نام‌های مجاز و یک شناسهٔ کوتاه مرحله."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from typing import Any

ALLOWED_EVENTS: frozenset[str] = frozenset(
    {
        "visit",
        "start",
        "sample_used",
        "preview_ok",
        "preview_error",
        "convert_started",
        "convert_ok",
        "convert_failed",
        "download_clicked",
        "feedback_submitted",
        "pdf_interest",
    }
)

_DETAIL_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_logger = logging.getLogger("md2farsi.events")


def configure_event_logging() -> None:
    """لاگ خطی JSON روی stderr بدون وابستگی به تنظیمات root."""
    _logger.setLevel(logging.INFO)
    if not _logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _logger.addHandler(handler)


def parse_event(payload: Mapping[str, Any]) -> tuple[str, str | None] | None:
    """رویداد را اعتبارسنجی می‌کند؛ هر چیز خارج از فهرست مجاز رد می‌شود."""
    event = payload.get("event")
    if not isinstance(event, str) or event not in ALLOWED_EVENTS:
        return None
    detail = payload.get("detail")
    if detail is None or detail == "":
        return event, None
    if not isinstance(detail, str) or not _DETAIL_RE.fullmatch(detail):
        return None
    return event, detail


def log_event(event: str, detail: str | None = None) -> None:
    data: dict[str, str] = {"event": event}
    if detail:
        data["detail"] = detail
    _logger.info(json.dumps(data, ensure_ascii=True, separators=(",", ":")))
