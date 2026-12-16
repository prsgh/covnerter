from __future__ import annotations

import json
import logging
import zipfile
from io import BytesIO

from fastapi.testclient import TestClient

import md2farsi.web.application as web_app
from md2farsi.web import create_app
from md2farsi.web.config import WebSettings

TOKEN = "security-token"
AUTH = {"X-CSRF-Token": TOKEN}


def make_client(**overrides):
    settings = WebSettings(
        max_body_bytes=overrides.pop("max_body_bytes", 500_000),
        max_chars=overrides.pop("max_chars", 10_000),
        rate_limit_per_min=overrides.pop("rate_limit_per_min", 1000),
        max_concurrency=overrides.pop("max_concurrency", 2),
    )
    app = create_app(settings, token=TOKEN)
    return app, TestClient(app)


def post(client: TestClient, path: str, payload: object):
    return client.post(
        path,
        content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **AUTH},
    )


def assert_security_headers(response):
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "base-uri 'none'" in csp


def test_oversized_body_is_rejected_before_parsing():
    _, client = make_client(max_body_bytes=1024, max_chars=100_000)
    response = post(client, "/api/preview", {"markdown": "x" * 5000})
    assert response.status_code == 413
    assert "حجم درخواست" in response.json()["error"]
    assert response.headers["cache-control"] == "no-store"
    assert_security_headers(response)


def test_oversized_text_chars_are_rejected():
    _, client = make_client(max_body_bytes=500_000, max_chars=50)
    response = post(client, "/api/preview", {"markdown": "س" * 51})
    assert response.status_code == 413
    assert "حداکثر 50" in response.json()["error"]
    convert = post(client, "/api/convert", {"markdown": "س" * 51})
    assert convert.status_code == 413
    assert_security_headers(convert)


def test_rate_limit_returns_429_with_retry_after():
    _, client = make_client(rate_limit_per_min=2)
    assert post(client, "/api/preview", {"markdown": "یک"}).status_code == 200
    assert post(client, "/api/preview", {"markdown": "دو"}).status_code == 200
    blocked = post(client, "/api/preview", {"markdown": "سه"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert "تعداد درخواست‌ها" in blocked.json()["error"]
    assert_security_headers(blocked)
    # درخواست مسدودشده نباید سهمیه را دوباره مصرف کند
    assert post(client, "/api/preview", {"markdown": "چهار"}).status_code == 429


def test_concurrency_gate_returns_429_then_recovers():
    app, client = make_client(max_concurrency=1)
    gate = app.state.gate
    assert gate.try_acquire() is True
    try:
        blocked = post(client, "/api/convert", {"markdown": "سلام"})
    finally:
        gate.release()
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "2"
    assert "در حال پردازش" in blocked.json()["error"]
    assert_security_headers(blocked)
    ok = post(client, "/api/convert", {"markdown": "سلام"})
    assert ok.status_code == 200
    assert ok.content[:2] == b"PK"


def test_unhandled_server_error_is_safe_and_has_headers(monkeypatch, caplog):
    _, client = make_client()
    secret = "secret-user-markdown-123"

    def boom(*args, **kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(web_app, "convert_to_bytes", boom)
    with caplog.at_level(logging.ERROR, logger="md2farsi.web"):
        response = post(client, "/api/convert", {"markdown": "سلام"})
    assert response.status_code == 500
    assert response.json() == {"error": "خطای داخلی سرور رخ داد."}
    assert secret not in response.text
    assert secret not in caplog.text
    assert_security_headers(response)


def test_security_headers_on_errors_static_and_fonts():
    _, client = make_client()
    responses = [
        client.get("/"),
        client.get("/app.js"),
        client.get("/style.css"),
        client.get("/font/Vazirmatn-Bold.ttf"),
        client.get("/missing"),
        client.get("/api/state?profile=nope"),
        client.post("/api/convert", json={"markdown": "سلام"}),
    ]
    for response in responses:
        assert_security_headers(response)
    assert responses[4].status_code == 404
    assert responses[5].status_code == 400
    assert responses[6].status_code == 403


def test_token_and_limits_are_per_app_instance():
    first = create_app(WebSettings(), token=None)
    second = create_app(WebSettings(), token=None)
    assert first.state.token != second.state.token
    client_a = TestClient(first)
    client_b = TestClient(second)
    assert first.state.token in client_a.get("/").text
    assert first.state.token not in client_b.get("/").text
    response = client_b.post(
        "/api/preview",
        content=b'{"markdown":"x"}',
        headers={"Content-Type": "application/json", "X-CSRF-Token": first.state.token},
    )
    assert response.status_code == 403
    assert first.state.rate_limiter is not second.state.rate_limiter
    assert first.state.gate is not second.state.gate


def test_document_warnings_are_not_written_to_logs(caplog):
    _, client = make_client()
    secret_path = "C:/Users/private/secret-folder/private.png"
    markdown = f"سلام\n\n![x]({secret_path})\n\n![y](https://example.com/private.png)\n"
    with caplog.at_level(logging.INFO):
        response = post(client, "/api/convert", {"markdown": markdown})
    assert response.status_code == 200
    report = json.loads(response.headers["x-report"])
    assert report["warnings"]
    assert secret_path in response.text or secret_path in response.headers["x-report"]
    assert "private-folder" not in caplog.text
    assert "example.com" not in caplog.text
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        assert not [name for name in archive.namelist() if name.startswith("word/media/")]


def test_default_web_app_module_exposes_app():
    from md2farsi.web import app

    assert app.title == "md2farsi"
    assert app.docs_url is None
    assert app.openapi_url is None
    assert app.state.settings.max_concurrency >= 1
    with TestClient(app) as client:
        health = client.get("/healthz")
    assert health.status_code == 200
