from __future__ import annotations

from pathlib import Path

import pytest

from md2farsi import ConvertOptions, convert_text
from md2farsi.diagnostics import WarningCode


def test_defaults_and_mapping_roundtrip():
    options = ConvertOptions()
    assert options.embed_fonts is True
    assert options.restrict_assets is False
    assert options.to_mapping()["digits"] is None
    assert ConvertOptions.from_mapping({"embed_fonts": False, "toc": True}) == ConvertOptions(
        embed_fonts=False, toc=True
    )
    assert ConvertOptions.from_mapping(options) is options
    assert ConvertOptions.from_mapping(None) == options


def test_rejects_unknown_option():
    with pytest.raises(ValueError, match="گزینهٔ ناشناخته"):
        ConvertOptions.from_mapping({"embed_fonts": False, "surprise": True})


@pytest.mark.parametrize(
    "payload",
    [
        {"embed_fonts": "no"},
        {"digits": "arabic"},
        {"zwnj": "maybe"},
    ],
)
def test_rejects_invalid_values(payload):
    with pytest.raises(ValueError):
        ConvertOptions.from_mapping(payload)


def test_rejects_non_mapping_options():
    with pytest.raises(ValueError, match="دیکشنری"):
        ConvertOptions.from_mapping(1)  # type: ignore[arg-type]


def test_convert_accepts_typed_options_and_emits_warning_items(tmp_path: Path):
    out = tmp_path / "out.docx"
    result = convert_text(
        "متن با تصویر گم‌شده\n\n![تصویر](missing.png)\n",
        out,
        options=ConvertOptions(embed_fonts=False),
    )
    assert result.ok
    assert result.warning_items
    assert result.warning_items[0].code is WarningCode.IMAGE_NOT_FOUND
    assert result.warnings == [item.message for item in result.warning_items]
    assert result.report["warnings"] == [item.to_dict() for item in result.warning_items]
    assert result.report["warnings"][0]["code"] == "image_not_found"


def test_old_dict_options_still_work(tmp_path: Path):
    out = tmp_path / "legacy.docx"
    result = convert_text("# عنوان\n\nمتن 1402\n", out, options={"embed_fonts": False, "digits": "latn"})
    assert result.ok
    assert result.report["embedded_fonts"] is False
