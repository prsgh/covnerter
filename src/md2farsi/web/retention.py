"""نگه‌داری ۷ روزهٔ ورودی/خروجی تبدیل برای پاسخگویی، با حذف خودکار پس از انقضا.

هر تبدیل موفق یک پوشهٔ جدا می‌گیرد: ``input.md``، ``output.docx`` و ``meta.json``.
فراداده فقط برای شناسایی و پاسخگویی است (زمان، پروفایل، اندازه‌ها و IP درخواست)؛
متن سند در لاگ‌ها چاپ نمی‌شود و دسترسی به فایل‌ها فقط از پنل ادمین ممکن است.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger("md2farsi.web.retention")


class RetentionStore:
    """ذخیرهٔ محدود به زمان روی دیسک؛ هر رکورد پس از ``retention_days`` حذف می‌شود."""

    def __init__(self, data_dir: str | Path | None = None, retention_days: int = 7) -> None:
        self.retention_days = max(1, int(retention_days))
        if data_dir is None:
            data_dir = Path(tempfile.mkdtemp(prefix="md2farsi-data-"))
        self.root = Path(data_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def _record_dir(self, record_id: str) -> Path:
        if not record_id or "/" in record_id or "\\" in record_id or record_id in {".", ".."}:
            raise ValueError("شناسهٔ رکورد نامعتبر است.")
        return self.root / record_id

    def save(
        self,
        *,
        markdown: str,
        output: bytes,
        filename: str,
        profile: str,
        client_ip: str,
        user_agent: str,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        record_id = uuid.uuid4().hex
        expires = now + timedelta(days=self.retention_days)
        meta: dict[str, Any] = {
            "id": record_id,
            "created_at": now.isoformat(),
            "expires_at": expires.isoformat(),
            "filename": filename,
            "profile": profile,
            "client_ip": client_ip,
            "user_agent": user_agent[:256],
            "input_chars": len(markdown),
            "input_bytes": len(markdown.encode("utf-8")),
            "output_bytes": len(output),
        }
        folder = self._record_dir(record_id)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "input.md").write_text(markdown, encoding="utf-8")
        (folder / "output.docx").write_bytes(output)
        (folder / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return meta

    def list_records(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        if not self.root.is_dir():
            return records
        for folder in sorted(self.root.iterdir(), key=lambda p: p.name):
            meta_path = folder / "meta.json"
            if folder.is_dir() and meta_path.is_file():
                try:
                    records.append(json.loads(meta_path.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
        records.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
        return records

    def delete(self, record_id: str) -> bool:
        folder = self._record_dir(record_id)
        if not folder.is_dir():
            return False
        shutil.rmtree(folder, ignore_errors=True)
        return True

    def purge_expired(self, *, now: datetime | None = None) -> int:
        """رکوردهای منقضی را حذف می‌کند و تعداد حذف‌شده‌ها را برمی‌گرداند."""
        moment = now or datetime.now(UTC)
        removed = 0
        for record in self.list_records():
            expires_raw = str(record.get("expires_at", ""))
            try:
                expires = datetime.fromisoformat(expires_raw)
            except ValueError:
                continue
            if expires <= moment and self.delete(str(record.get("id", ""))):
                removed += 1
        return removed

    def total_bytes(self) -> int:
        total = 0
        for record in self.list_records():
            total += int(record.get("input_bytes", 0)) + int(record.get("output_bytes", 0))
        return total

    def count(self) -> int:
        return len(self.list_records())
