from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from md2farsi.web import create_app
from md2farsi.web.config import WebSettings
from md2farsi.web.limits import ConversionGate

MD = "# سلام دنیا\n\nمتن آزمون نگه‌داری.\n"


def _client(tmp_path: Path, *, admin_token: str = "") -> TestClient:
    settings = WebSettings(data_dir=tmp_path / "data", admin_token=admin_token)
    return TestClient(create_app(settings, token="test-token"))


def _convert(client: TestClient) -> object:
    return client.post(
        "/api/convert",
        json={"markdown": MD, "profile": "default", "filename": "sample.md"},
        headers={"X-CSRF-Token": "test-token"},
    )


def test_convert_retains_files_for_seven_days(tmp_path: Path):
    client = _client(tmp_path)
    response = _convert(client)
    assert response.status_code == 200
    reference_id = response.headers.get("x-reference-id")
    assert reference_id
    store_dir = tmp_path / "data" / reference_id
    assert (store_dir / "input.md").read_text(encoding="utf-8") == MD
    assert (store_dir / "output.docx").read_bytes()[:2] == b"PK"
    meta = json.loads((store_dir / "meta.json").read_text(encoding="utf-8"))
    created = datetime.fromisoformat(meta["created_at"])
    expires = datetime.fromisoformat(meta["expires_at"])
    assert timedelta(days=6, hours=23) < expires - created <= timedelta(days=7)
    assert meta["filename"] == "sample.md"
    assert meta["profile"] == "default"


def test_retention_purges_only_expired_records(tmp_path: Path):
    client = _client(tmp_path)
    first = _convert(client)
    first_id = first.headers["x-reference-id"]
    # رکورد را به گذشته برگردان تا منقضی شود
    meta_path = tmp_path / "data" / first_id / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["expires_at"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    second = _convert(client)  # تبدیل دوم هنگام ذخیره، منقضی‌ها را پاک می‌کند
    assert second.status_code == 200
    assert not (tmp_path / "data" / first_id).exists()
    assert (tmp_path / "data" / second.headers["x-reference-id"]).exists()


def test_admin_panel_disabled_without_token(tmp_path: Path):
    client = _client(tmp_path)
    assert client.get("/admin").status_code == 404
    assert client.get("/api/admin/status").status_code == 404


def test_admin_status_files_and_delete(tmp_path: Path):
    client = _client(tmp_path, admin_token="secret-test-token")
    assert client.get("/admin").status_code == 200
    assert client.get("/api/admin/status").status_code == 403
    assert (
        client.get("/api/admin/status", headers={"X-Admin-Token": "wrong"}).status_code == 403
    )

    response = _convert(client)
    file_id = response.headers["x-reference-id"]
    headers = {"X-Admin-Token": "secret-test-token"}

    status = client.get("/api/admin/status", headers=headers)
    assert status.status_code == 200
    body = status.json()
    assert body["convert_ok"] == 1
    assert body["retained_files"] == 1
    assert body["retention_days"] == 7
    assert body["brand"] == "مارک‌فا"

    files = client.get("/api/admin/files", headers=headers).json()
    assert files["count"] == 1
    assert files["files"][0]["id"] == file_id

    assert client.delete(f"/api/admin/files/{file_id}", headers=headers).status_code == 204
    assert client.get("/api/admin/files", headers=headers).json()["count"] == 0
    assert client.delete(f"/api/admin/files/{file_id}", headers=headers).status_code == 404


def test_gate_acquire_waits_for_a_free_slot():
    gate = ConversionGate(1)
    assert gate.acquire(timeout=0.1) is True
    assert gate.in_use == 1
    assert gate.acquire(timeout=0.05) is False
    gate.release()
    assert gate.in_use == 0
    assert gate.acquire(timeout=0.1) is True
    gate.release()
