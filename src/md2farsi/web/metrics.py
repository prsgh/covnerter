"""شمارنده‌های درون‌حافظه‌ای سرویس برای پنل ادمین (بدون متن سند و بدون دادهٔ ماندگار)."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime


class ServiceMetrics:
    def __init__(self) -> None:
        self.started_at = datetime.now(UTC)
        self._started_monotonic = time.monotonic()
        self._lock = threading.Lock()
        self.preview_ok = 0
        self.preview_failed = 0
        self.convert_ok = 0
        self.convert_failed = 0
        self.convert_rejected_busy = 0
        self.events = 0
        self.bytes_in = 0
        self.bytes_out = 0
        self.retention_saved = 0
        self.retention_failed = 0
        self._duration_total = 0.0
        self._duration_max = 0.0

    def record_preview(self, ok: bool) -> None:
        with self._lock:
            if ok:
                self.preview_ok += 1
            else:
                self.preview_failed += 1

    def record_convert(
        self, ok: bool, *, bytes_in: int = 0, bytes_out: int = 0, duration: float = 0.0
    ) -> None:
        with self._lock:
            if ok:
                self.convert_ok += 1
                self.bytes_in += bytes_in
                self.bytes_out += bytes_out
                self._duration_total += max(0.0, duration)
                self._duration_max = max(self._duration_max, duration)
            else:
                self.convert_failed += 1

    def record_busy(self) -> None:
        with self._lock:
            self.convert_rejected_busy += 1

    def record_event(self) -> None:
        with self._lock:
            self.events += 1

    def record_retention(self, ok: bool) -> None:
        with self._lock:
            if ok:
                self.retention_saved += 1
            else:
                self.retention_failed += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            avg = self._duration_total / self.convert_ok if self.convert_ok else 0.0
            return {
                "started_at": self.started_at.isoformat(),
                "uptime_seconds": round(time.monotonic() - self._started_monotonic, 1),
                "preview_ok": self.preview_ok,
                "preview_failed": self.preview_failed,
                "convert_ok": self.convert_ok,
                "convert_failed": self.convert_failed,
                "convert_rejected_busy": self.convert_rejected_busy,
                "events": self.events,
                "bytes_in": self.bytes_in,
                "bytes_out": self.bytes_out,
                "retention_saved": self.retention_saved,
                "retention_failed": self.retention_failed,
                "convert_avg_seconds": round(avg, 3),
                "convert_max_seconds": round(self._duration_max, 3),
            }
