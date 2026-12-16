"""اپلیکیشن وب ناشناس md2farsi: فقط ورودی/خروجی HTTP روی لایهٔ کاربرد."""

from __future__ import annotations

import html
import json
import logging
import re
import secrets
import urllib.parse
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from .. import fonts as fonts_mod
from ..options import ConvertOptions
from ..service import (
    build_state,
    convert_to_bytes,
    list_profiles,
    render_preview,
    report_header,
    safe_filename,
)
from ..theme import ProfileError
from .config import WebSettings
from .events import configure_event_logging, log_event, parse_event
from .limits import ConversionGate, SlidingWindowRateLimiter

logger = logging.getLogger("md2farsi.web")

ASSETS_DIR = Path(__file__).resolve().parent.parent / "gui_assets"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
STATIC_FILES: dict[str, tuple[str, str]] = {
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
FONT_NAME_RE = re.compile(r"^Vazirmatn-(Regular|Bold)\.ttf$")
MAX_REPORT_WARNINGS = 20

WEB_FEATURES: dict[str, bool] = {
    "web": True,
    "save_profile": False,
    "reference_docx": False,
    "events": True,
    "feedback": True,
}

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
_HTTP_MESSAGES = {
    400: "درخواست نامعتبر است.",
    403: "اجازهٔ انجام این درخواست وجود ندارد.",
    404: "مسیر درخواستی پیدا نشد.",
    405: "این متد برای این مسیر مجاز نیست.",
    413: "حجم درخواست بیش از حد مجاز است.",
    415: "نوع محتوای درخواست پشتیبانی نمی‌شود.",
    429: "تعداد درخواست‌ها زیاد است؛ کمی بعد دوباره تلاش کنید.",
    500: "خطای داخلی سرور رخ داد.",
}


def _error(status: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message}, headers=headers)


def _render_index(token: str) -> str:
    index = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    return index.replace("{{TOKEN}}", html.escape(token, quote=True))


def _profile_from(value: object, allowed: list[str]) -> str:
    if value is None or value == "":
        return "default" if "default" in allowed else allowed[0]
    if not isinstance(value, str) or value not in allowed:
        raise HTTPException(
            status_code=400,
            detail="پروفایل انتخاب‌شده معتبر نیست یا در نسخهٔ وب مجاز نیست.",
        )
    return value


def _settings_from(value: object) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise HTTPException(status_code=400, detail="تنظیمات پنل نامعتبر است.")
    return value


def _markdown_from(payload: dict[str, Any], settings: WebSettings, *, required: bool) -> str:
    raw = payload.get("markdown", "")
    if not isinstance(raw, str):
        raise HTTPException(status_code=400, detail="متن ورودی باید رشته باشد.")
    if len(raw) > settings.max_chars:
        raise HTTPException(
            status_code=413,
            detail=f"متن ورودی بیش از حد مجاز است؛ حداکثر {settings.max_chars} نویسه.",
        )
    if required and not raw.strip():
        raise HTTPException(status_code=400, detail="متنی برای تبدیل وجود ندارد.")
    return raw


def _reject_reference(payload: dict[str, Any]) -> None:
    if "reference" in payload or "reference_docx" in payload:
        raise HTTPException(
            status_code=400,
            detail="بارگذاری سند مرجع در نسخهٔ وب فعال نیست.",
        )


def _web_options(payload: dict[str, Any]) -> ConvertOptions:
    raw = {
        "embed_fonts": payload.get("embed_fonts", True),
        "digits": payload.get("digits") or None,
        "zwnj": payload.get("zwnj") or None,
        "cover": payload.get("cover", False),
        "toc": payload.get("toc", False),
        "verify": True,
        "restrict_assets": True,
    }
    try:
        return ConvertOptions.from_mapping(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


async def _read_json(request: Request, settings: WebSettings) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail="نوع محتوای درخواست باید JSON باشد.")
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            length = int(declared)
        except ValueError:
            raise HTTPException(status_code=400, detail="سربرگ طول درخواست نامعتبر است.") from None
        if length > settings.max_body_bytes:
            raise HTTPException(status_code=413, detail="حجم درخواست بیش از حد مجاز است.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > settings.max_body_bytes:
            raise HTTPException(status_code=413, detail="حجم درخواست بیش از حد مجاز است.")
    if not body:
        raise HTTPException(status_code=400, detail="بدنهٔ درخواست خالی است.")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=400, detail="بدنهٔ درخواست باید JSON معتبر باشد.") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="ساختار درخواست نامعتبر است.")
    return payload


def create_app(settings: WebSettings | None = None, *, token: str | None = None) -> FastAPI:
    """ساخت نمونهٔ مستقل اپلیکیشن (برای تست و اجرا) بدون حالت سراسری قابل تغییر."""
    cfg = settings or WebSettings.from_env()
    csrf_token = token or secrets.token_urlsafe(24)
    configure_event_logging()

    application = FastAPI(
        title="md2farsi",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.state.settings = cfg
    application.state.token = csrf_token
    application.state.rate_limiter = SlidingWindowRateLimiter(cfg.rate_limit_per_min)
    application.state.gate = ConversionGate(cfg.max_concurrency)

    @application.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 - مرز نهایی خطای سرور
            logger.error("unhandled error: %s", type(exc).__name__)
            response = _error(500, _HTTP_MESSAGES[500])
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        path = request.url.path
        if path == "/" or path == "/healthz" or path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif path in STATIC_FILES or path.startswith("/font/"):
            response.headers.setdefault("Cache-Control", "public, max-age=3600")
        return response

    @application.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else ""
        default = _HTTP_MESSAGES.get(exc.status_code, "درخواست نامعتبر است.")
        if detail and detail not in {"Not Found", "Method Not Allowed", default}:
            message = detail
        else:
            message = default
        headers = dict(exc.headers) if exc.headers else None
        return _error(exc.status_code, message, headers)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(400, "ساختار درخواست نامعتبر است.")

    def require_token(request: Request) -> None:
        supplied = request.headers.get("x-csrf-token", "")
        expected: str = request.app.state.token
        if not secrets.compare_digest(supplied, expected):
            raise HTTPException(status_code=403, detail="توکن درخواست نامعتبر است.")

    def check_rate(request: Request) -> None:
        host = request.client.host if request.client and request.client.host else "unknown"
        allowed, retry = request.app.state.rate_limiter.allow(host)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=_HTTP_MESSAGES[429],
                headers={"Retry-After": str(retry)},
            )

    def bundled_profiles() -> list[str]:
        return list_profiles(include_user=False)

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index(request: Request) -> HTMLResponse:
        return HTMLResponse(_render_index(request.app.state.token))

    @application.get("/healthz", include_in_schema=False)
    async def healthz() -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "md2farsi", "version": __version__})

    @application.get("/app.js", include_in_schema=False)
    @application.get("/style.css", include_in_schema=False)
    async def static_asset(request: Request) -> Response:
        filename, media_type = STATIC_FILES[request.url.path]
        content = (ASSETS_DIR / filename).read_bytes()
        return Response(content=content, media_type=media_type)

    @application.get("/font/{name}", include_in_schema=False)
    async def font_file(name: str) -> Response:
        if not FONT_NAME_RE.fullmatch(name):
            raise HTTPException(status_code=404, detail="فایل فونت پیدا نشد.")
        font_path = fonts_mod.find_font(name)
        if font_path is None:
            raise HTTPException(status_code=404, detail="فایل فونت پیدا نشد.")
        return Response(content=font_path.read_bytes(), media_type="font/ttf")

    @application.get("/api/state")
    async def api_state(request: Request, profile: str = "default") -> JSONResponse:
        allowed = bundled_profiles()
        name = _profile_from(profile, allowed)
        try:
            state = build_state(name, fonts=[fonts_mod.FONT_FAMILY], include_user_profiles=False)
        except ProfileError as exc:
            return _error(400, str(exc))
        state["features"] = dict(WEB_FEATURES)
        state["version"] = __version__
        return JSONResponse(state)

    @application.post("/api/preview")
    async def api_preview(request: Request) -> JSONResponse:
        require_token(request)
        check_rate(request)
        payload = await _read_json(request, request.app.state.settings)
        _reject_reference(payload)
        allowed = bundled_profiles()
        profile = _profile_from(payload.get("profile"), allowed)
        settings = _settings_from(payload.get("settings"))
        markdown = _markdown_from(payload, request.app.state.settings, required=False)
        try:
            rendered = await run_in_threadpool(
                render_preview, markdown, profile=profile, settings=settings
            )
        except (ProfileError, ValueError) as exc:
            return _error(400, str(exc))
        return JSONResponse({"html": rendered})

    @application.post("/api/convert")
    async def api_convert(request: Request) -> Response:
        require_token(request)
        check_rate(request)
        payload = await _read_json(request, request.app.state.settings)
        _reject_reference(payload)
        allowed = bundled_profiles()
        profile = _profile_from(payload.get("profile"), allowed)
        settings = _settings_from(payload.get("settings"))
        markdown = _markdown_from(payload, request.app.state.settings, required=True)
        options = _web_options(payload)
        gate: ConversionGate = request.app.state.gate
        acquired = await run_in_threadpool(gate.try_acquire)
        if not acquired:
            return _error(
                429,
                "سرور در حال پردازش درخواست‌های دیگری است؛ چند لحظه بعد دوباره تلاش کنید.",
                {"Retry-After": "2"},
            )
        try:
            output = await run_in_threadpool(
                convert_to_bytes,
                markdown,
                profile=profile,
                settings=settings,
                options=options,
            )
        except (ProfileError, ValueError) as exc:
            return _error(400, str(exc))
        finally:
            gate.release()

        name = safe_filename(payload.get("filename"), "document.md")
        stem = re.sub(r"\.(md|markdown|txt)$", "", name, flags=re.IGNORECASE) or "document"
        download_name = urllib.parse.quote(stem + ".docx")
        return Response(
            content=output.data,
            media_type=DOCX_MIME,
            headers={
                "Content-Disposition": f"attachment; filename=\"document.docx\"; filename*=UTF-8''{download_name}",
                "X-Report": report_header(output.result, max_warnings=MAX_REPORT_WARNINGS),
            },
        )

    @application.post("/api/events")
    async def api_events(request: Request) -> Response:
        require_token(request)
        check_rate(request)
        payload = await _read_json(request, request.app.state.settings)
        parsed = parse_event(payload)
        if parsed is None:
            raise HTTPException(status_code=400, detail="رویداد نامعتبر است.")
        event, detail = parsed
        log_event(event, detail)
        return Response(status_code=204)

    return application


app = create_app()
