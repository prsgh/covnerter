from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUI = ROOT / "src" / "md2farsi" / "gui_assets"


def test_user_facing_text_uses_persian_yeh_and_kaf():
    # قاعدهٔ برند: در متن رابط کاربری از ی/ک فارسی (06CC/06A9) استفاده می‌شود،
    # نه ی/ک عربی؛ و پیشوندهای «می/نمی» با نیم‌فاصله (ZWNJ) نوشته می‌شوند، نه فاصلهٔ معمولی.
    for path in sorted(GUI.iterdir()):
        if path.suffix not in {".html", ".js", ".css"}:
            continue
        text = path.read_text(encoding="utf-8")
        assert "\u064a" not in text, f"ی عربی در {path.name}"
        assert "\u0643" not in text, f"ک عربی در {path.name}"
        assert not re.search(r"(?<![\u200c\w])(می|نمی) (?=[\u0600-\u06ff])", text), path.name


def test_brand_name_in_index():
    html = (GUI / "index.html").read_text(encoding="utf-8")
    assert "مارک‌فا" in html
    assert "تبدیل‌گر فایل مارک‌داون فارسی" in html
    assert "privacyNote" not in html
