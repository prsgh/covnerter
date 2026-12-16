"""محدودیت‌های ساده و درون‌حافظه‌ای برای MVP (نرخ و هم‌زمانی)."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    """پنجرهٔ لغزان در حافظه برای هر کلید (مثلاً IP)."""

    def __init__(
        self,
        limit: int,
        window_seconds: float = 60.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = max(1, int(limit))
        self.window_seconds = float(window_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        """آیا درخواست مجاز است؟ خروجی دوم ثانیه‌های پیشنهادی Retry-After است."""
        now = self._clock()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry = max(1, int(bucket[0] + self.window_seconds - now) + 1)
                return False, retry
            bucket.append(now)
            self._prune(now, cutoff, keep=key)
            return True, 0

    def _prune(self, now: float, cutoff: float, *, keep: str) -> None:
        if len(self._hits) <= 2048:
            return
        stale = [
            key
            for key, bucket in self._hits.items()
            if key != keep and (not bucket or bucket[-1] <= cutoff)
        ]
        for key in stale:
            self._hits.pop(key, None)


class ConversionGate:
    """حداکثر تعداد تبدیل هم‌زمان در همین نمونه؛ تلاش برای گرفتن جای خالی بدون انتظار."""

    def __init__(self, max_concurrency: int) -> None:
        self.max_concurrency = max(1, int(max_concurrency))
        self._semaphore = threading.BoundedSemaphore(self.max_concurrency)

    def try_acquire(self) -> bool:
        return self._semaphore.acquire(blocking=False)

    def release(self) -> None:
        self._semaphore.release()
