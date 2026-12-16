from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from md2farsi import service
from md2farsi.diagnostics import WarningCode
from md2farsi.theme import ProfileError


def test_settings_overlay_filters_values():
    overlay = service.settings_overlay(
        {
            "persian": "  Vazirmatn  ",
            "size": 13,
            "line": 99,
            "styles": {"body": "Tahoma", "bad": "  "},
            "unrelated": "ignored",
        }
    )
    assert overlay == {
        "fonts": {"persian": "Vazirmatn", "size": 13.0, "styles": {"body": "Tahoma"}}
    }
    assert service.settings_overlay("not-a-dict") == {}


def test_line_overlay_validation():
    assert service.settings_overlay({"line": 99, "size": 2}) == {}
    assert service.settings_overlay({"line": 1.5}) == {"fonts": {"line": 1.5}}


def test_render_preview_uses_profile_and_settings():
    html = service.render_preview("# سلام\n\nمتن **تست**", profile="academic")
    assert "<h1>سلام</h1>" in html
    assert "<strong>تست</strong>" in html
    html2 = service.render_preview("# سلام", settings={"size": 16})
    assert "font-size:16.0pt" in html2


def test_build_state_and_errors():
    state = service.build_state("default", fonts=["Vazirmatn"], include_user_profiles=False)
    assert state["name"] == "default"
    assert "default" in state["profiles"]
    assert state["fonts"] == ["Vazirmatn"]
    assert state["settings"]["labels"]["body"]
    assert "body" in state["settings"]["resolved"]
    with pytest.raises(ProfileError):
        service.build_state("does-not-exist", include_user_profiles=False)


def test_convert_to_bytes_is_stateless(monkeypatch, tmp_path: Path):
    created: list[Path] = []
    real_mkdtemp = tempfile.mkdtemp

    def fake_mkdtemp(prefix=None, dir=None):
        path = real_mkdtemp(prefix=prefix, dir=str(tmp_path))
        created.append(Path(path))
        return path

    monkeypatch.setattr(service.tempfile, "mkdtemp", fake_mkdtemp)
    output = service.convert_to_bytes(
        "# عنوان\n\nمتن 1402 با تصویر گم‌شده\n\n![x](nope.png)\n",
        options={"embed_fonts": False, "verify": True},
    )
    assert output.data[:2] == b"PK"
    assert output.report["verify"]["ok"] is True
    assert output.warnings
    assert output.warning_items[0].code is WarningCode.IMAGE_NOT_FOUND
    assert output.report["warnings"][0]["code"] == "image_not_found"
    assert created and all(not path.exists() for path in created)


def test_convert_to_bytes_cleans_up_on_failure(monkeypatch, tmp_path: Path):
    created: list[Path] = []
    real_mkdtemp = tempfile.mkdtemp

    def fake_mkdtemp(prefix=None, dir=None):
        path = real_mkdtemp(prefix=prefix, dir=str(tmp_path))
        created.append(Path(path))
        return path

    monkeypatch.setattr(service.tempfile, "mkdtemp", fake_mkdtemp)
    with pytest.raises(ValueError):
        service.convert_to_bytes("text", options={"embed_fonts": False, "unknown": 1})
    assert created and all(not path.exists() for path in created)


def test_convert_to_bytes_rejects_non_string():
    with pytest.raises(ValueError):
        service.convert_to_bytes(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        service.render_preview(None)  # type: ignore[arg-type]
