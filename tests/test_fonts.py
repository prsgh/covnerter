from __future__ import annotations

from pathlib import Path

from md2farsi import convert_text, fonts
from md2farsi.diagnostics import WarningCode
from md2farsi.theme import DEFAULTS, PROFILE_TEMPLATE


def test_default_variants_align_with_theme():
    assert fonts.DEFAULT_VARIANTS == ("Regular", "Bold")
    assert DEFAULTS["fonts"]["embed"]["variants"] == ["Regular", "Bold"]
    assert 'variants = ["Regular", "Bold"]' in PROFILE_TEMPLATE


def test_ensure_fonts_never_downloads(monkeypatch):
    monkeypatch.setattr(fonts, "find_font", lambda name: None)

    def boom(*args, **kwargs):
        raise AssertionError("ensure_fonts نباید شبکه را صدا بزند")

    monkeypatch.setattr(fonts, "_download", boom)
    warnings: list[str] = []
    items = []
    assert fonts.ensure_fonts(warnings=warnings, warning_items=items) == {}
    assert len(warnings) == 2
    assert [item.code for item in items] == [WarningCode.FONT_MISSING, WarningCode.FONT_MISSING]


def test_ensure_fonts_finds_bundled_font_without_network(monkeypatch, tmp_path: Path):
    font_file = tmp_path / "Vazirmatn-Regular.ttf"
    font_file.write_bytes(b"\x00" * 25000)
    monkeypatch.setattr(fonts, "font_source_dirs", lambda: [tmp_path])
    monkeypatch.setattr(fonts, "_download", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    warnings: list[str] = []
    files = fonts.ensure_fonts(["Regular"], warnings=warnings)
    assert files == {"Regular": font_file}
    assert warnings == []


def test_missing_fonts_at_conversion_do_not_fail_or_hit_network(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(fonts, "find_font", lambda name: None)
    monkeypatch.setattr(fonts, "_download", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    out = tmp_path / "out.docx"
    result = convert_text("# عنوان\n\nمتن\n", out, options={"embed_fonts": True})
    assert result.ok
    assert result.report["embedded_fonts"] is False
    codes = {item.code for item in result.warning_items}
    assert WarningCode.FONT_MISSING in codes
    assert all("code" in item for item in result.report["warnings"])


def test_fetch_fonts_downloads_only_when_called(monkeypatch, tmp_path: Path):
    calls: list[str] = []
    data = b"\x00\x01\x00\x00" + b"\x00" * 30000
    monkeypatch.setattr(fonts, "font_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(fonts, "find_font", lambda name: None)

    def fake_download(variant: str, timeout: int = 45) -> bytes:
        calls.append(variant)
        return data

    monkeypatch.setattr(fonts, "_download", fake_download)
    result = fonts.fetch_fonts(["Regular"], quiet=True)
    assert calls == ["Regular"]
    assert result.files["Regular"].read_bytes() == data
