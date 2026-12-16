from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import pytest

from md2farsi import convert_text
from md2farsi.builder import DocBuilder
from md2farsi.diagnostics import WarningCode
from md2farsi.theme import load_profile

FIGURE = Path(__file__).parent / "fixtures" / "figure.png"


def _restricted_builder(base_dir: Path) -> DocBuilder:
    return DocBuilder(
        load_profile("default"),
        base_dir=base_dir,
        options={"restrict_assets": True, "embed_fonts": False},
    )


def test_restricted_asset_allows_relative_path_inside_base(tmp_path: Path):
    base = tmp_path / "base"
    (base / "images").mkdir(parents=True)
    shutil.copy(FIGURE, base / "images" / "ok.png")
    builder = _restricted_builder(base)
    resolved = builder._resolve_asset("images/ok.png")
    assert resolved == (base / "images" / "ok.png").resolve()
    assert builder.warning_items == []


@pytest.mark.parametrize(
    "src",
    [
        "../outside.png",
        "images/../../outside.png",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "\\\\server\\share\\x.png",
        "C:relative.png",
    ],
)
def test_restricted_asset_blocks_traversal_and_absolute_paths(tmp_path: Path, src: str):
    base = tmp_path / "base"
    (base / "images").mkdir(parents=True)
    builder = _restricted_builder(base)
    assert builder._resolve_asset(src) is None
    assert builder.warning_items
    assert builder.warning_items[-1].code is WarningCode.IMAGE_PATH_BLOCKED


def test_restricted_asset_blocks_symlink_escape(tmp_path: Path):
    base = tmp_path / "base"
    base.mkdir()
    outside = tmp_path / "outside.png"
    shutil.copy(FIGURE, outside)
    link = base / "link.png"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("ساخت لینک نمادین در این محیط ممکن نیست")
    builder = _restricted_builder(base)
    assert builder._resolve_asset("link.png") is None
    assert builder.warning_items[-1].code is WarningCode.IMAGE_PATH_BLOCKED


def test_restricted_asset_remote_url_is_ignored(tmp_path: Path):
    builder = _restricted_builder(tmp_path)
    assert builder._resolve_asset("https://example.com/a.png") is None
    assert builder.warning_items[-1].code is WarningCode.IMAGE_REMOTE_IGNORED


def test_restricted_asset_missing_file_inside_base(tmp_path: Path):
    base = tmp_path / "base"
    base.mkdir()
    builder = _restricted_builder(base)
    assert builder._resolve_asset("images/missing.png") is None
    assert builder.warning_items == []


def test_conversion_restrict_assets_blocks_reading_server_file(tmp_path: Path):
    base = tmp_path / "request"
    base.mkdir()
    outside = tmp_path / "secret.png"
    shutil.copy(FIGURE, outside)
    markdown = "![بیرون](../secret.png)\n\n![درون](ok.png)\n"
    shutil.copy(FIGURE, base / "ok.png")
    out = tmp_path / "out.docx"
    result = convert_text(
        markdown,
        out,
        base_dir=base,
        options={"embed_fonts": False, "restrict_assets": True},
    )
    codes = [item.code for item in result.warning_items]
    assert WarningCode.IMAGE_PATH_BLOCKED in codes
    with zipfile.ZipFile(out) as archive:
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
    assert len(media) == 1


def test_unrestricted_absolute_path_keeps_legacy_behavior(tmp_path: Path):
    outside = tmp_path / "figure.png"
    shutil.copy(FIGURE, outside)
    builder = DocBuilder(load_profile("default"), base_dir=tmp_path / "elsewhere", options={"embed_fonts": False})
    assert builder._resolve_asset(str(outside)) == outside.resolve()
