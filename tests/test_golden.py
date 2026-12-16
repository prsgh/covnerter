"""قفل رفتار خروجی: هر تغییر ناخواسته در XML یا بستهٔ docx این‌جا لو می‌رود.

اگر تغییری عمدی است، ابتدا دلیلش را در docs/PLAN.md ثبت کنید، سپس هش‌ها را
به‌روز کنید.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import pytest

from md2farsi import convert

FIXTURE = Path(__file__).parent / "fixtures" / "torture.md"

PART_HASHES = {
    "word/document.xml": "cd430ec2babe9442a047b710cb5f5a13bc7d671501173fe47afe6dd0bb48bad2",
    "word/styles.xml": "16fdfa7f2e6bfa297b729d2c0bcbd44c347e401a3a514af6d4baa0c9b0b33fde",
    "word/numbering.xml": "94f976deb2e58c2b410e4736da18473607e8539b10c58926fb98ced6fd05d833",
    "word/settings.xml": "48e482759092cd34bfffbb2d12a1fb57b1fadfc31670d402b122db039233cb5e",
    "docProps/core.xml": "9d7cd1adbdaf3a471b9ef9405277a95ab13b8a512f7ad9a9acb840fd7abbe0f6",
}
PACKAGE_HASH_PLAIN = "93398ae904f7600bfc4ecc5c1b610272f3ea0d435f67b468765b4333666f7332"
PACKAGE_HASH_EMBEDDED = "19870490ef6f18a72f94bf10385012b2593c440c8854172eff232293fb2e7929"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(scope="module")
def plain_docx(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("golden") / "torture.docx"
    convert(FIXTURE, out, options={"embed_fonts": False})
    return out


def test_parts_match_golden(plain_docx: Path):
    with zipfile.ZipFile(plain_docx) as archive:
        actual = {name: _sha256(archive.read(name)) for name in PART_HASHES}
    for name, expected in PART_HASHES.items():
        assert actual[name] == expected, (
            f"بخش {name} با خروجی مرجع فرق کرد. اگر تغییر عمدی است، docs/PLAN.md را به‌روز و هش را ثبت کنید."
        )


def test_package_without_fonts_matches_golden(plain_docx: Path):
    assert _sha256(plain_docx.read_bytes()) == PACKAGE_HASH_PLAIN


def test_package_with_embedded_fonts_matches_golden(tmp_path: Path):
    out = tmp_path / "embedded.docx"
    result = convert(FIXTURE, out, options={"embed_fonts": True})
    assert result.report["embedded_fonts"] is True
    assert _sha256(out.read_bytes()) == PACKAGE_HASH_EMBEDDED
