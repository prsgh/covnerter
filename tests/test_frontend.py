from __future__ import annotations

import re
from pathlib import Path

from md2farsi.gui import LOCAL_FEATURES
from md2farsi.web.events import ALLOWED_EVENTS

ASSETS = Path(__file__).resolve().parent.parent / "src" / "md2farsi" / "gui_assets"
HTML = (ASSETS / "index.html").read_text(encoding="utf-8")
JS = (ASSETS / "app.js").read_text(encoding="utf-8")
CSS = (ASSETS / "style.css").read_text(encoding="utf-8")


def test_frontend_has_mvp_controls_and_hidden_by_default_web_only_parts():
    for element_id in (
        "sampleBtn",
        "progress",
        "saveGroup",
        "refControl",
        "followup",
        "feedbackBox",
        "feedbackOptions",
        "pdfBox",
        "pdfBtn",
        "feedbackThanks",
        "pdfThanks",
    ):
        assert f'id="{element_id}"' in HTML
    for hidden_id in ("saveGroup", "refControl", "followup", "feedbackBox", "pdfBox"):
        match = re.search(rf'<[^>]*id="{hidden_id}"[^>]*>', HTML)
        assert match is not None
        assert "hidden" in match.group(0), hidden_id


def test_frontend_is_csp_friendly_without_inline_handlers_or_scripts():
    assert "window.MD2FARSI_TOKEN" not in HTML
    assert 'name="md2farsi-token"' in HTML
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", HTML, flags=re.IGNORECASE | re.DOTALL)
    assert scripts == ["", "\n  "] or all(not body.strip() for body in scripts)
    assert not re.search(r"\son[a-z]+\s*=", HTML, flags=re.IGNORECASE)
    assert not re.search(r"\son[a-z]+\s*=", JS)
    assert "javascript:" not in JS.lower()


def test_frontend_tracks_allowed_funnel_events_only():
    for name in ALLOWED_EVENTS:
        assert f'"{name}"' in JS, name
    tracked = set(re.findall(r'track\("([a-z_]+)"', JS))
    assert tracked <= ALLOWED_EVENTS
    assert {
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
    } <= set(ALLOWED_EVENTS)
    # گزارش تبدیل با DOM امن ساخته می‌شود، نه innerHTML
    assert "report.innerHTML" not in JS
    assert "replaceChildren" in JS
    assert 'fetch("/api/events"' in JS
    assert "keepalive: true" in JS


def test_frontend_features_and_local_flags():
    assert LOCAL_FEATURES == {
        "web": False,
        "save_profile": True,
        "reference_docx": True,
        "events": False,
        "feedback": False,
    }
    assert "features.save_profile" in JS
    assert "features.reference_docx" in JS
    assert "features.events" in JS
    assert "features.feedback" in JS
    # در وب هیچ ارسال reference بدون پرچم فعال انجام نمی‌شود
    assert "features.reference_docx && refBase64" in JS
    assert "saveGroup.hidden = !features.save_profile" in JS
    assert "refControl.hidden = !features.reference_docx" in JS


def test_frontend_has_mobile_keyboard_and_reduced_motion_styles():
    assert "@media (max-width: 720px)" in CSS
    assert ":focus-visible" in CSS
    assert "visually-hidden" in CSS
    assert "prefers-reduced-motion" in CSS
    assert ".progress-bar" in CSS
    assert ".privacy-bar" not in CSS
    assert ".followup" in CSS
    assert 'class="visually-hidden"' in HTML
    assert "aria-live=\"polite\"" in HTML


def test_frontend_uses_readable_ui_font_sizes():
    assert "font-size: 12px" not in CSS
    assert "font-size: 16px" in CSS
    assert "font-size: 14.5px" in CSS
    preview_block = CSS.split(".preview-area {", 1)[1].split("}", 1)[0]
    assert "font-size: 17px" in preview_block
    textarea_block = CSS.split("textarea {", 1)[1].split("}", 1)[0]
    assert "font-size: 16px" in textarea_block
    controls_block = CSS.split(".controls {", 1)[1].split("}", 1)[0]
    assert "font-size: 14.5px" in controls_block


def test_sample_and_feedback_copy_exist():
    assert "نمونهٔ تبدیل مارک‌داون فارسی" in JS
    assert "این خروجی چقدر به کارتان آمد؟" in HTML
    assert "PDF هم می‌خواهم" in HTML
    assert "privacyNote" not in HTML
    assert "/logo.png" in HTML
