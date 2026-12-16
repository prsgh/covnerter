from __future__ import annotations

import io
import json
import logging
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from md2farsi import __version__
from md2farsi.verify import verify_docx
from md2farsi.web import create_app
from md2farsi.web.config import WebSettings

TOKEN = "test-token"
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


def post_json(client: TestClient, path: str, payload: object, *, headers: dict[str, str] | None = None):
    merged = {"Content-Type": "application/json", **AUTH}
    if headers:
        merged.update(headers)
    return client.post(path, content=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=merged)


@pytest.fixture()
def web():
    return make_client()


def test_index_and_static_assets_are_served_with_security_headers(web):
    _, client = web
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'name="md2farsi-token" content="test-token"' in response.text
    assert "{{TOKEN}}" not in response.text
    assert "window.MD2FARSI_TOKEN" not in response.text
    csp = response.headers["content-security-policy"]
    assert "script-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"

    js = client.get("/app.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]
    css = client.get("/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    assert client.get("/nope.txt").status_code == 404


def test_fonts_only_allow_bundled_vazirmatn_files(web):
    _, client = web
    regular = client.get("/font/Vazirmatn-Regular.ttf")
    assert regular.status_code == 200
    assert regular.headers["content-type"] == "font/ttf"
    assert len(regular.content) > 20_000
    bold = client.get("/font/Vazirmatn-Bold.ttf")
    assert bold.status_code == 200
    for path in (
        "/font/..%2F..%2Fpyproject.toml",
        "/font/%2e%2e%2fsecret.ttf",
        "/font/Other-Regular.ttf",
        "/font/Vazirmatn-Regular.ttf.bak",
    ):
        assert client.get(path).status_code == 404


def test_healthz(web):
    _, client = web
    response = client.get("/healthz")
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "ok", "service": "md2farsi", "version": __version__}
    assert response.headers["x-content-type-options"] == "nosniff"


def test_state_lists_only_bundled_profiles_and_web_features(web):
    _, client = web
    response = client.get("/api/state")
    assert response.status_code == 200
    data = response.json()
    assert {"default", "academic", "report"} <= set(data["profiles"])
    assert "test-token" not in json.dumps(data)
    assert data["features"] == {
        "web": True,
        "save_profile": False,
        "reference_docx": False,
        "events": True,
        "feedback": True,
    }
    assert data["name"] == "default"
    assert data["fonts"] == ["Vazirmatn"]
    assert data["settings"]["roles"]
    academic = client.get("/api/state?profile=academic").json()
    assert academic["name"] == "academic"


def test_state_rejects_unknown_and_path_profiles(web):
    _, client = web
    for name in ("does-not-exist", "../../profiles/default", "C:/Windows/win.ini", "profiles/default"):
        response = client.get("/api/state", params={"profile": name})
        assert response.status_code == 400
        assert "پروفایل" in response.json()["error"]


def test_mutations_require_csrf_token(web):
    _, client = web
    for path in ("/api/preview", "/api/convert", "/api/events"):
        response = client.post(path, json={"markdown": "سلام"})
        assert response.status_code == 403
        assert "توکن" in response.json()["error"]
        wrong = post_json(client, path, {"markdown": "سلام"}, headers={"X-CSRF-Token": "wrong"})
        assert wrong.status_code == 403


def test_request_body_validation_errors_are_persian(web):
    _, client = web
    assert client.post("/api/preview", content=b"{}", headers={"Content-Type": "text/plain", **AUTH}).status_code == 415
    bad_json = client.post("/api/preview", content=b"{broken", headers={"Content-Type": "application/json", **AUTH})
    assert bad_json.status_code == 400
    assert "JSON" in bad_json.json()["error"]
    empty = client.post("/api/preview", content=b"", headers={"Content-Type": "application/json", **AUTH})
    assert empty.status_code == 400
    not_object = post_json(client, "/api/preview", ["سلام"])
    assert not_object.status_code == 400
    # پیام‌ها فارسی و پاسخ‌ها JSON هستند
    for response in (bad_json, empty, not_object):
        assert response.headers["content-type"].startswith("application/json")
        assert response.json()["error"]
        assert response.headers["content-security-policy"]


def test_preview_success_and_errors(web):
    _, client = web
    ok = post_json(client, "/api/preview", {"markdown": "# سلام\n\nمتن **تست**", "profile": "academic"})
    assert ok.status_code == 200
    html = ok.json()["html"]
    assert "<h1>سلام</h1>" in html
    assert "<strong>تست</strong>" in html
    assert ok.headers["cache-control"] == "no-store"

    empty = post_json(client, "/api/preview", {"markdown": ""})
    assert empty.status_code == 200
    assert "متنی برای پیش‌نمایش نیست" in empty.json()["html"]

    bad_settings = post_json(client, "/api/preview", {"markdown": "سلام", "settings": {"styles": {"nope": "X"}}})
    assert bad_settings.status_code == 400
    not_dict_settings = post_json(client, "/api/preview", {"markdown": "سلام", "settings": "x"})
    assert not_dict_settings.status_code == 400
    bad_markdown = post_json(client, "/api/preview", {"markdown": 123})
    assert bad_markdown.status_code == 400
    bad_profile = post_json(client, "/api/preview", {"markdown": "سلام", "profile": "../default"})
    assert bad_profile.status_code == 400


def test_reference_upload_is_rejected(web):
    _, client = web
    for path in ("/api/preview", "/api/convert"):
        for payload in (
            {"markdown": "سلام", "reference": "UEsDBBQ="},
            {"markdown": "سلام", "reference": None},
            {"markdown": "سلام", "reference_docx": "x"},
        ):
            response = post_json(client, path, payload)
            assert response.status_code == 400
            assert "سند مرجع" in response.json()["error"]


def test_convert_returns_real_verified_docx_with_report_header(web, tmp_path: Path):
    _, client = web
    response = post_json(
        client,
        "/api/convert",
        {
            "markdown": "# عنوان گزارش\n\nمتن 1402 با «آزمایش» و `code`.\n\n- یک\n- دو\n",
            "filename": "گزارش من.md",
            "profile": "report",
            "toc": True,
            "cover": False,
            "digits": "",
            "zwnj": "",
            "embed_fonts": True,
            "settings": {"size": 12},
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "filename*=UTF-8''" in disposition
    assert "/" not in disposition and "\\" not in disposition
    header = response.headers["x-report"]
    header.encode("latin-1")
    report = json.loads(header)
    assert report["embedded_fonts"] is True
    assert report["report"]["heading"] == 1
    assert report["warnings"] == []

    target = tmp_path / "web.docx"
    target.write_bytes(response.content)
    verification = verify_docx(target)
    assert verification.ok, verification.report_text()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
        assert "word/document.xml" in names
        assert any(name.startswith("word/fonts/") for name in names)


def test_convert_rejects_empty_text_bad_options_and_bad_filename(web):
    _, client = web
    assert post_json(client, "/api/convert", {"markdown": "   \n"}).status_code == 400
    bad_bool = post_json(client, "/api/convert", {"markdown": "سلام", "embed_fonts": "no"})
    assert bad_bool.status_code == 400
    assert "embed_fonts" in bad_bool.json()["error"]
    bad_digits = post_json(client, "/api/convert", {"markdown": "سلام", "digits": "arabic"})
    assert bad_digits.status_code == 400
    bad_zwnj = post_json(client, "/api/convert", {"markdown": "سلام", "zwnj": "fullish"})
    assert bad_zwnj.status_code == 400

    ok = post_json(client, "/api/convert", {"markdown": "سلام", "filename": "../../evil name.md"})
    assert ok.status_code == 200
    disposition = ok.headers["content-disposition"]
    assert "/" not in disposition and "\\" not in disposition


def test_convert_restricts_asset_paths_in_web_mode(web):
    _, client = web
    markdown = "متن\n\n![secret](C:/Windows/win.ini)\n\n![up](../../etc/passwd)\n"
    response = post_json(client, "/api/convert", {"markdown": markdown})
    assert response.status_code == 200
    report = json.loads(response.headers["x-report"])
    blocked = [item for item in report["warnings"] if "مجاز نیست" in item]
    assert len(blocked) == 2
    assert any("C:/Windows/win.ini" in item for item in blocked)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert not [name for name in archive.namelist() if name.startswith("word/media/")]


def test_events_allow_only_known_names_and_do_not_log_content(web, caplog):
    _, client = web
    secret_text = "متن محرمانه کاربر"
    with caplog.at_level(logging.INFO, logger="md2farsi.events"):
        ok = post_json(
            client,
            "/api/events",
            {"event": "convert_ok", "detail": "profile_report", "markdown": secret_text},
        )
    assert ok.status_code == 204
    assert "convert_ok" in caplog.text
    assert "profile_report" in caplog.text
    assert secret_text not in caplog.text
    payload_lines = [json.loads(record.getMessage()) for record in caplog.records if record.name == "md2farsi.events"]
    assert payload_lines[-1] == {"event": "convert_ok", "detail": "profile_report"}

    unknown = post_json(client, "/api/events", {"event": "document_uploaded"})
    assert unknown.status_code == 400
    assert "رویداد" in unknown.json()["error"]
    bad_detail = post_json(client, "/api/events", {"event": "visit", "detail": "متن آزاد"})
    assert bad_detail.status_code == 400
    long_detail = post_json(client, "/api/events", {"event": "visit", "detail": "a" * 40})
    assert long_detail.status_code == 400
    for name in (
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
    ):
        assert post_json(client, "/api/events", {"event": name}).status_code == 204


def test_unknown_post_api_route_returns_persian_404(web):
    _, client = web
    response = post_json(client, "/api/settings/save", {"name": "mine"})
    assert response.status_code == 404
    assert "پیدا نشد" in response.json()["error"]
