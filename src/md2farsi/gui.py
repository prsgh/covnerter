"""رابط وب محلی (فقط loopback) با پیش‌نمایش زنده و تبدیل."""

from __future__ import annotations

import base64
import html
import json
import mimetypes
import re
import secrets
import shutil
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ir
from .md_parse import parse_markdown
from .theme import (
    FONT_ROLES,
    ProfileError,
    apply_overrides,
    available_profiles,
    load_profile,
    save_profile,
)

ASSETS_DIR = Path(__file__).resolve().parent / "gui_assets"
MAX_BODY = 12 * 1024 * 1024
SESSION_TOKEN = secrets.token_urlsafe(24)
CACHE_DIR: Path | None = None


# ------------------------------------------------------------------ settings
STYLE_ROLE_LABELS = {
    "body": "متن اصلی",
    "title": "عنوان سند",
    "subtitle": "زیرعنوان",
    "heading": "همهٔ تیترها (پایه)",
    "h1": "تیتر ۱",
    "h2": "تیتر ۲",
    "h3": "تیتر ۳",
    "h4": "تیتر ۴",
    "h5": "تیتر ۵",
    "h6": "تیتر ۶",
    "quote": "نقل‌قول",
    "code": "کد",
    "caption": "زیرنویس جدول و تصویر",
    "table": "متن جدول",
    "list": "فهرست",
    "header": "سرصفحه",
    "footer": "پاصفحه",
}


def _settings_overlay(raw: object) -> dict:
    """تنظیمات پنل را به جدول پروفایل (فقط fonts) تبدیل می‌کند."""
    if not isinstance(raw, dict):
        return {}
    fonts: dict = {}
    persian = raw.get("persian")
    if isinstance(persian, str) and persian.strip():
        fonts["persian"] = persian.strip()[:80]
    for key, low, high in (("size", 6.0, 30.0), ("line", 1.0, 3.0)):
        raw_value = raw.get(key)
        if raw_value is None:
            continue
        try:
            value = round(float(raw_value), 2)
        except (TypeError, ValueError):
            continue
        if low <= value <= high:
            fonts[key] = value
    styles = raw.get("styles")
    if isinstance(styles, dict):
        clean = {
            str(role).strip().lower(): str(font).strip()[:80]
            for role, font in styles.items()
            if isinstance(font, str) and font.strip()
        }
        if clean:
            fonts["styles"] = clean
    return {"fonts": fonts} if fonts else {}


def _profile_settings(profile) -> dict:
    explicit = profile.get("fonts.styles", {}) or {}
    if not isinstance(explicit, dict):
        explicit = {}
    return {
        "persian": profile.persian_font,
        "size": profile.body_size,
        "line": profile.line_spacing,
        "styles": {role: str(explicit[role]) for role in FONT_ROLES if role in explicit},
        "resolved": profile.style_fonts(),
        "labels": STYLE_ROLE_LABELS,
        "roles": list(FONT_ROLES),
    }


def _installed_fonts() -> list[str]:
    """خانواده‌های فونت نصب‌شده روی ویندوز + فونت‌های همراه ابزار."""
    names: set[str] = set()
    if sys.platform == "win32":
        try:
            import winreg
        except ImportError:
            winreg = None  # type: ignore[assignment]
        if winreg is not None:
            for hive, subkey in (
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        index = 0
                        while True:
                            try:
                                value_name, _, _ = winreg.EnumValue(key, index)
                            except OSError:
                                break
                            index += 1
                            label = re.sub(r"\s*\((TrueType|OpenType|All res)\)\s*$", "", value_name)
                            label = re.sub(
                                r"(?i)\s+(regular|bold|italic|bold italic|oblique|light|medium|semibold|semi bold|"
                                r"black|thin|heavy|book|extrabold|extralight|extra bold|extra light|condensed|narrow)$",
                                "",
                                label,
                            )
                            if label and not label.lower().startswith("@"):
                                names.add(label)
                except OSError:
                    continue
    from . import fonts as fonts_mod

    for folder in fonts_mod.font_source_dirs():
        if folder.is_dir():
            for file in folder.glob("*.ttf"):
                names.add(file.stem.split("-")[0])
    return sorted(names, key=lambda item: item.lower())


def _cache_dir() -> Path:
    global CACHE_DIR
    if CACHE_DIR is None:
        from .theme import PROJECT_ROOT

        CACHE_DIR = PROJECT_ROOT / ".cache" / "gui"
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR


# ------------------------------------------------------------------ preview
def _inlines_html(inlines: list[ir.Inline]) -> str:
    out: list[str] = []
    for inline in inlines:
        if inline.kind == "image":
            out.append(f'<span class="missing-image">[تصویر: {html.escape(inline.alt or inline.src or "")}]</span>')
            continue
        if inline.kind == "br":
            out.append("<br>")
            continue
        if inline.kind == "footnote":
            out.append(f'<sup class="fn">{html.escape(inline.text)}</sup>')
            continue
        text = html.escape(inline.text)
        if inline.kind == "code":
            text = f"<code>{text}</code>"
        if inline.bold:
            text = f"<strong>{text}</strong>"
        if inline.italic:
            text = f"<em>{text}</em>"
        if inline.strike:
            text = f"<s>{text}</s>"
        if inline.link:
            text = (
                f'<a href="{html.escape(inline.link)}" target="_blank" rel="noopener">{text}</a>'
            )
        out.append(text)
    return "".join(out)


def render_html(document: ir.Document, profile=None) -> str:
    blocks: list[str] = []
    profile = profile or load_profile("default")

    def render_list(block: ir.ListBlock, depth: int = 0) -> str:
        tag = "ol" if block.ordered else "ul"
        items = []
        for item in block.items:
            inner = []
            for sub in item:
                if isinstance(sub, ir.ListBlock):
                    inner.append(render_list(sub, depth + 1))
                elif isinstance(sub, ir.Paragraph):
                    inner.append(_inlines_html(sub.inlines))
                else:
                    inner.append(render_block(sub))
            items.append(f"<li>{''.join(inner)}</li>")
        return f"<{tag}>{''.join(items)}</{tag}>"

    def render_block(block: ir.Block) -> str:
        if isinstance(block, ir.Heading):
            return f"<h{block.level}>{_inlines_html(block.inlines)}</h{block.level}>"
        if isinstance(block, ir.Paragraph):
            return f"<p>{_inlines_html(block.inlines)}</p>"
        if isinstance(block, ir.CodeBlock):
            return f"<pre><code>{html.escape(block.text)}</code></pre>"
        if isinstance(block, ir.ListBlock):
            return render_list(block)
        if isinstance(block, ir.Quote):
            return "<blockquote>" + "".join(render_block(sub) for sub in block.blocks) + "</blockquote>"
        if isinstance(block, ir.Table):
            head = "".join(f"<th>{_inlines_html(cell)}</th>" for cell in block.header)
            body = "".join(
                "<tr>" + "".join(f"<td>{_inlines_html(cell)}</td>" for cell in row) + "</tr>"
                for row in block.rows
            )
            return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
        if isinstance(block, ir.Rule):
            return "<hr>"
        if isinstance(block, ir.ImageBlock):
            return f'<p class="figure"><span class="missing-image">[تصویر: {html.escape(block.alt or block.src)}]</span><br><small>{html.escape(block.alt)}</small></p>'
        if isinstance(block, ir.Footnotes):
            items = "".join(f"<li>{_inlines_html(inlines)}</li>" for _, inlines in block.items)
            return f"<h2>پی‌نوشت‌ها</h2><ol class='footnotes'>{items}</ol>"
        return ""

    for block in document.blocks:
        blocks.append(render_block(block))

    body = "\n".join(blocks) or "<p class='empty'>متنی برای پیش‌نمایش نیست.</p>"
    size = profile.body_size
    line = profile.line_spacing
    return (
        f'<style>{_preview_css(profile)}</style>'
        f'<div class="preview-doc" dir="rtl" style="font-size:{size}pt;line-height:{line};">{body}</div>'
    )


def _css_font(name: str) -> str:
    """نام فونت را برای درج امن در CSS تمیز می‌کند."""
    cleaned = "".join(ch for ch in str(name) if ch not in "'\";{}<>\\")
    return cleaned.strip() or "Vazirmatn"


def _preview_css(profile) -> str:
    rules = [
        f".preview-doc{{font-family:'{_css_font(profile.style_font('body'))}', Tahoma, sans-serif;}}",
    ]
    for level in range(1, 7):
        rules.append(
            f".preview-doc h{level}{{font-family:'{_css_font(profile.style_font(f'h{level}'))}', Tahoma, sans-serif;}}"
        )
    rules.append(f".preview-doc blockquote{{font-family:'{_css_font(profile.style_font('quote'))}', Tahoma, sans-serif;}}")
    rules.append(f".preview-doc table{{font-family:'{_css_font(profile.style_font('table'))}', Tahoma, sans-serif;}}")
    rules.append(f".preview-doc pre, .preview-doc code{{font-family:'{_css_font(profile.style_font('code'))}', monospace;}}")
    rules.append(f".preview-doc ul, .preview-doc ol{{font-family:'{_css_font(profile.style_font('list'))}', Tahoma, sans-serif;}}")
    rules.append(f".preview-doc figcaption, .preview-doc small{{font-family:'{_css_font(profile.style_font('caption'))}', Tahoma, sans-serif;}}")
    return "".join(rules)


# ------------------------------------------------------------------ server
class Handler(BaseHTTPRequestHandler):
    server_version = "md2farsi-gui/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass

    # ---- helpers
    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _check_csrf(self) -> bool:
        token = self.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(token, SESSION_TOKEN):
            self._json(403, {"error": "توکن نامعتبر است."})
            return False
        origin = self.headers.get("Origin")
        port = self.server.server_port  # type: ignore[attr-defined]
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            self._json(403, {"error": "منشأ درخواست مجاز نیست."})
            return False
        return True

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            raise ValueError("حجم درخواست نامعتبر است.")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    # ---- routes
    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            index = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
            index = index.replace("{{TOKEN}}", SESSION_TOKEN)
            self._send(200, index.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path in ("/app.js", "/style.css"):
            target = ASSETS_DIR / path.lstrip("/")
            self._send(200, target.read_bytes(), mimetypes.guess_type(str(target))[0] or "text/plain")
            return
        if path.startswith("/font/"):
            name = Path(urllib.parse.unquote(path[len("/font/"):])).name
            from . import fonts as fonts_mod

            font_path = fonts_mod.find_font(name)
            if font_path is not None and font_path.suffix == ".ttf":
                self._send(200, font_path.read_bytes(), "font/ttf")
                return
            self._send(404, b"not found", "text/plain")
            return
        if path == "/api/profiles":
            self._json(200, {"profiles": available_profiles() or ["default"]})
            return
        if path == "/api/state":
            query = urllib.parse.parse_qs(parsed.query)
            name = (query.get("profile") or ["default"])[0] or "default"
            try:
                profile = load_profile(name)
            except ProfileError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(
                200,
                {
                    "profiles": available_profiles() or ["default"],
                    "fonts": _installed_fonts(),
                    "settings": _profile_settings(profile),
                    "name": profile.name,
                },
            )
            return
        self._send(404, "صفحه پیدا نشد.".encode(), "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_csrf():
            return
        path = urllib.parse.urlparse(self.path).path
        try:
            payload = self._read_json()
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"error": f"درخواست نامعتبر: {exc}"})
            return

        markdown = str(payload.get("markdown") or "")
        profile_name = str(payload.get("profile") or "default")
        options = {
            "digits": payload.get("digits") or None,
            "zwnj": payload.get("zwnj") or None,
            "cover": bool(payload.get("cover")),
            "toc": bool(payload.get("toc")),
            "embed_fonts": bool(payload.get("embed_fonts", True)),
        }

        settings = payload.get("settings")

        if path == "/api/preview":
            try:
                profile = apply_overrides(load_profile(profile_name), _settings_overlay(settings))
                document = parse_markdown(markdown)
                self._json(200, {"html": render_html(document, profile)})
            except ProfileError as exc:
                self._json(400, {"error": str(exc)})
            return

        if path == "/api/settings/save":
            name = str(payload.get("name") or "").strip()
            if not name:
                self._json(400, {"error": "یک نام برای پروفایل بدهید."})
                return
            try:
                base = load_profile(profile_name)
                target = save_profile(name, _settings_overlay(settings), base=base)
            except (ProfileError, OSError) as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(
                200,
                {"saved": target.stem, "profiles": available_profiles(), "path": str(target)},
            )
            return

        if path == "/api/convert":
            name = _safe_name(str(payload.get("filename") or "document.md"))
            try:
                profile_obj = apply_overrides(load_profile(profile_name), _settings_overlay(settings))
            except ProfileError as exc:
                self._json(400, {"error": str(exc)})
                return
            reference = payload.get("reference")
            temp_dir = Path(tempfile.mkdtemp(dir=str(_cache_dir())))
            try:
                reference_path = None
                if reference:
                    reference_path = temp_dir / "reference.docx"
                    reference_path.write_bytes(base64.b64decode(reference))
                target = temp_dir / "out.docx"
                result = convert_text_safe(
                    markdown,
                    target,
                    profile=profile_obj,
                    options=options,
                    base_dir=temp_dir,
                    reference_docx=reference_path,
                )
                data = target.read_bytes()
                download_name = urllib.parse.quote(name.replace(".md", "") + ".docx")
                self._send(
                    200,
                    data,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    {
                        "Content-Disposition": f"attachment; filename*=UTF-8''{download_name}",
                        "X-Report": _report_header(result),
                    },
                )
            except (ProfileError, ValueError, RuntimeError, OSError) as exc:
                self._json(400, {"error": str(exc)})
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
            return

        self._json(404, {"error": "مسیر API پیدا نشد."})


def convert_text_safe(markdown, target, *, profile, options, base_dir, reference_docx=None):
    from . import convert_text

    return convert_text(
        markdown,
        target,
        profile=profile,
        reference_docx=reference_docx,
        options=options,
        base_dir=base_dir,
    )


def _report_header(result) -> str:
    """هشدارها را برای هدر HTTP به ASCII خالص تبدیل می‌کند (هدر فقط latin-1 می‌پذیرد)."""
    return json.dumps(
        {
            "warnings": result.warnings,
            "report": result.report.get("blocks", {}),
            "normalize": result.report.get("normalize", {}),
            "embedded_fonts": result.report.get("embedded_fonts", False),
        },
        ensure_ascii=True,
    )


def _safe_name(name: str) -> str:
    cleaned = "".join(ch for ch in name if ch.isalnum() or ch in "._- ").strip()
    cleaned = cleaned.replace(" ", "_")[:80]
    return cleaned or "document.md"


def serve(port: int = 8765, *, open_browser: bool = True) -> int:
    import sys

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as exc:
        print(f"خطا: پورت {port} آزاد نیست ({exc}). پورت دیگری با --port بدهید.")
        return 2
    url = f"http://127.0.0.1:{port}/"
    if getattr(sys, "frozen", False):
        print(f"رابط وب md2farsi روی {url} بالا آمد. برای پایان این پنجره را ببندید.")
    else:
        print(f"رابط وب md2farsi روی {url} بالا آمد. برای پایان Ctrl+C را بزنید.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nسرور متوقف شد.")
    finally:
        server.server_close()
    return 0
