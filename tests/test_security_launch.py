from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from md2farsi.web import create_app
from md2farsi.web.application import _is_trusted_proxy, client_ip
from md2farsi.web.config import WebSettings


def _fake_request(peer: str, headers: dict[str, str], trusted: tuple[str, ...]):
    return SimpleNamespace(
        client=SimpleNamespace(host=peer),
        headers=headers,
        app=SimpleNamespace(state=SimpleNamespace(settings=WebSettings(trusted_proxies=trusted))),
    )


def test_forwarded_for_only_from_trusted_proxy():
    trusted = ("172.18.0.0/16",)
    req = _fake_request("172.18.0.3", {"x-forwarded-for": "203.0.113.9, 172.18.0.3"}, trusted)
    assert client_ip(req) == "203.0.113.9"
    # جعلِ سمت چپ زنجیره نادیده گرفته می‌شود؛ اولین IP غیرمطمئن از راست، واقعی است
    req_spoof = _fake_request(
        "172.18.0.3", {"x-forwarded-for": "1.1.1.1, 203.0.113.9, 172.18.0.3"}, trusted
    )
    assert client_ip(req_spoof) == "203.0.113.9"
    # پروکسی غیرمطمئن نمی‌تواند IP جعل کند
    req2 = _fake_request("198.51.100.5", {"x-forwarded-for": "203.0.113.9"}, trusted)
    assert client_ip(req2) == "198.51.100.5"
    # مقدار نامعتبر در XFF نادیده گرفته می‌شود
    req3 = _fake_request("172.18.0.3", {"x-forwarded-for": "not-an-ip"}, trusted)
    assert client_ip(req3) == "172.18.0.3"
    assert _is_trusted_proxy("172.18.9.9", trusted) is True
    assert _is_trusted_proxy("10.0.0.1", trusted) is False
    assert _is_trusted_proxy("testclient", trusted) is False


def test_logo_served_and_security_headers_present(tmp_path):
    settings = WebSettings(data_dir=tmp_path / "data")
    client = TestClient(create_app(settings, token="t"))
    logo = client.get("/logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"] == "image/png"
    assert logo.content[:8] == b"\x89PNG\r\n\x1a\n"
    home = client.get("/")
    assert home.headers["x-content-type-options"] == "nosniff"
    assert "Content-Security-Policy" in home.headers
    assert "privacyNote" not in home.text


def test_admin_file_id_traversal_rejected(tmp_path):
    settings = WebSettings(data_dir=tmp_path / "data", admin_token="tok")
    client = TestClient(create_app(settings, token="t"))
    res = client.delete("/api/admin/files/..%2F..%2Fsecret", headers={"X-Admin-Token": "tok"})
    assert res.status_code in {400, 404}
    assert not (tmp_path / "secret").exists()
