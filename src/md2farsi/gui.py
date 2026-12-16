"""رابط وب محلی (فقط loopback) با پیش‌نمایش زنده و تبدیل."""

from __future__ import annotations

import base64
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

from .preview import render_html as render_html
from .service import (
    build_state,
    convert_to_bytes,
    render_preview,
)
from .service import settings_overlay as _settings_overlay
from .theme import (
    ProfileError,
    available_profiles,
    save_profile,
)

ASSETS_DIR = Path(__file__).resolve().parent / "gui_assets"
MAX_BODY = 12 * 1024 * 1024
SESSION_TOKEN = secrets.token_urlsafe(24)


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
                state = build_state(name, fonts=_installed_fonts())
            except ProfileError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, state)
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
                rendered = render_preview(markdown, profile=profile_name, settings=settings)
                self._json(200, {"html": rendered})
            except (ProfileError, ValueError) as exc:
                self._json(400, {"error": str(exc)})
            return

        if path == "/api/settings/save":
            name = str(payload.get("name") or "").strip()
            if not name:
                self._json(400, {"error": "یک نام برای پروفایل بدهید."})
                return
            try:
                from .theme import load_profile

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
            reference = payload.get("reference")
            temp_dir = Path(tempfile.mkdtemp(prefix="md2farsi-gui-"))
            try:
                reference_path = None
                if reference:
                    reference_path = temp_dir / "reference.docx"
                    reference_path.write_bytes(base64.b64decode(reference))
                output = convert_to_bytes(
                    markdown,
                    profile=profile_name,
                    settings=settings,
                    options=options,
                    reference_docx=reference_path,
                )
                download_name = urllib.parse.quote(name.replace(".md", "") + ".docx")
                self._send(
                    200,
                    output.data,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    {
                        "Content-Disposition": f"attachment; filename*=UTF-8''{download_name}",
                        "X-Report": _report_header(output.result),
                    },
                )
            except (ProfileError, ValueError, RuntimeError, OSError) as exc:
                self._json(400, {"error": str(exc)})
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
            return

        self._json(404, {"error": "مسیر API پیدا نشد."})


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
