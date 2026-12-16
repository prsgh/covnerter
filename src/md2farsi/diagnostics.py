"""هشدارهای کدمند و پایدار برای تبدیل.

پیام‌ها قابل تغییرند، اما کدها بخشی از قرارداد ماشینی (API/قیف) هستند.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class WarningCode(StrEnum):
    IMAGE_REMOTE_IGNORED = "image_remote_ignored"
    IMAGE_NOT_FOUND = "image_not_found"
    IMAGE_PATH_BLOCKED = "image_path_blocked"
    IMAGE_INSERT_FAILED = "image_insert_failed"
    LINK_NOT_REGISTERED = "link_not_registered"
    FONT_INVALID = "font_invalid"
    FONT_MISSING = "font_missing"


@dataclass(frozen=True, slots=True)
class WarningItem:
    code: WarningCode
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": str(self.code), "message": self.message}
