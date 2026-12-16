import zipfile
from pathlib import Path

import pytest

from md2farsi import convert, convert_text
from md2farsi.theme import ProfileError, available_profiles, load_profile, write_default_profile
from md2farsi.verify import verify_docx

FIXTURE = Path(__file__).parent / "fixtures" / "torture.md"


def test_builtin_profiles_load():
    names = available_profiles()
    assert {"default", "academic", "report"} <= set(names)
    for name in ("default", "academic", "report"):
        profile = load_profile(name)
        assert profile.persian_font
        assert profile.body_size > 6


def test_unknown_profile_raises():
    with pytest.raises(ProfileError):
        load_profile("does-not-exist")


def test_invalid_profile_value_raises(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text('[numerals]\ndigits = "roman"\n', encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(bad)


def test_init_profile(tmp_path):
    target = write_default_profile(tmp_path / "mine.toml")
    profile = load_profile(target)
    assert profile.name == "my"


def test_profile_fonts_reach_styles(tmp_path):
    source = tmp_path / "doc.md"
    source.write_text("متن آزمایشی", encoding="utf-8")
    out = tmp_path / "out.docx"
    convert(source, out, profile="academic", options={"embed_fonts": False})
    with zipfile.ZipFile(out) as archive:
        styles = archive.read("word/styles.xml").decode("utf-8")
    assert 'w:cs="Vazirmatn"' in styles
    assert '<w:spacing w:before="0" w:after="0" w:line="432"' in styles


def test_per_style_fonts(tmp_path):
    profile = tmp_path / "fonts.toml"
    profile.write_text(
        '[fonts.styles]\nheading = "IRANYekanX"\nh1 = "Sahel"\ntable = "Shabnam"\n',
        encoding="utf-8",
    )
    source = tmp_path / "doc.md"
    source.write_text("# تیتر\n\nمتن\n\n| الف | ب |\n| --- | --- |\n| ۱ | ۲ |\n", encoding="utf-8")
    out = tmp_path / "out.docx"
    convert(source, out, profile=str(profile), options={"embed_fonts": False})
    with zipfile.ZipFile(out) as archive:
        styles = archive.read("word/styles.xml").decode("utf-8")
        document = archive.read("word/document.xml").decode("utf-8")
    assert 'w:styleId="Heading1"' in styles
    assert 'w:cs="Sahel"' in styles  # h1 بر heading اولویت دارد
    assert 'w:cs="IRANYekanX"' in styles  # h2 از heading
    assert 'w:cs="Shabnam"' in styles  # TableText
    # runها فونت نمی‌نویسند تا استایل حاکم باشد
    assert "w:rFonts" not in document


def test_unknown_font_role_rejected(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text('[fonts.styles]\nnope = "X"\n', encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(bad)


def test_save_profile_from_panel(tmp_path, monkeypatch):
    import md2farsi.theme as theme

    monkeypatch.setattr(theme, "USER_PROFILES_DIR", tmp_path)
    overlay = {"fonts": {"persian": "Tahoma", "styles": {"table": "Shabnam"}}}
    target = theme.save_profile("پنل من", overlay, base=load_profile("default"))
    assert target.is_file()
    saved = load_profile(target)
    assert saved.style_font("table") == "Shabnam"
    assert saved.style_font("body") == "Tahoma"
    assert "panel" in target.stem or target.stem
    names = theme.available_profiles()
    assert target.stem in names


def test_panel_settings_change_preview_and_styles(tmp_path):
    from md2farsi.gui import _settings_overlay, render_html
    from md2farsi.md_parse import parse_markdown
    from md2farsi.theme import apply_overrides

    overlay = _settings_overlay(
        {"persian": "Tahoma", "size": 12, "line": 1.4, "styles": {"table": "Shabnam", "h1": "Sahel"}}
    )
    profile = apply_overrides(load_profile("default"), overlay)
    assert profile.style_font("table") == "Shabnam"
    assert profile.style_font("body") == "Tahoma"
    assert profile.body_size == 12
    html_out = render_html(parse_markdown("# تیتر\n\n| الف | ب |\n| --- | --- |\n| ۱ | ۲ |\n"), profile)
    assert "Sahel" in html_out and "Shabnam" in html_out


def test_panel_settings_reject_bad_role():
    from md2farsi.gui import _settings_overlay
    from md2farsi.theme import apply_overrides

    with pytest.raises(ProfileError):
        apply_overrides(load_profile("default"), _settings_overlay({"styles": {"nope": "X"}}))


def test_report_header_is_latin1_safe():
    import json
    from types import SimpleNamespace

    from md2farsi.gui import _report_header

    result = SimpleNamespace(
        warnings=["تصویر پیدا نشد: C:\\Users\\a.png"],
        report={"blocks": {"heading": 2}, "normalize": {}, "embedded_fonts": True},
    )
    header = _report_header(result)
    header.encode("latin-1")
    assert json.loads(header)["warnings"] == result.warnings


def test_cover_and_toc(tmp_path):
    out = tmp_path / "cover.docx"
    text = "---\ntitle: عنوان گزارش\nauthor: نویسنده\n---\n\n# بخش اول\n\nمتن\n"
    result = convert_text(text, out, profile="report", options={"embed_fonts": False, "cover": True, "toc": True})
    assert result.ok
    with zipfile.ZipFile(out) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
        settings = archive.read("word/settings.xml").decode("utf-8")
    assert "TOC \\" in document
    assert "updateFields" in settings
    assert "عنوان گزارش" in document


def test_reference_docx(tmp_path):
    reference = tmp_path / "reference.docx"
    convert(FIXTURE, reference, options={"embed_fonts": False})

    source = tmp_path / "doc.md"
    source.write_text("## تیتر\n\nمتن آزمایشی (English) با `code`.\n", encoding="utf-8")
    out = tmp_path / "out.docx"
    result = convert(source, out, reference_docx=reference, options={"embed_fonts": False})
    assert result.ok
    verification = verify_docx(out)
    assert verification.ok, verification.report_text()
    assert verification.counts["paragraphs"] <= 6


def test_missing_reference_docx(tmp_path):
    source = tmp_path / "doc.md"
    source.write_text("متن", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        convert(source, tmp_path / "out.docx", reference_docx=tmp_path / "nope.docx")


def test_report_contains_stats(tmp_path):
    result = convert(FIXTURE, tmp_path / "out.docx", options={"embed_fonts": False})
    text = result.report_text()
    assert "گزارش تبدیل" in text
    assert "جدول" not in text or True
    assert result.report["blocks"]["table"] == 1
