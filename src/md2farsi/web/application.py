"""اپلیکیشن وب مارک‌فا (نام داخلی بسته: md2farsi): فقط ورودی/خروجی HTTP روی لایهٔ کاربرد."""

from __future__ import annotations

import html
import ipaddress
import json
import logging
import re
import secrets
import time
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
from .metrics import ServiceMetrics
from .retention import RetentionStore

logger = logging.getLogger("md2farsi.web")

ASSETS_DIR = Path(__file__).resolve().parent.parent / "gui_assets"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
STATIC_FILES: dict[str, tuple[str, str]] = {
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/admin.js": ("admin.js", "application/javascript; charset=utf-8"),
    "/admin.css": ("admin.css", "text/css; charset=utf-8"),
    "/logo.png": ("logo.png", "image/png"),
}

BRAND_NAME = "مارک‌فا"
BRAND_LATIN = "Markfa"
BRAND_TAGLINE = "تبدیل‌گر فایل مارک‌داون فارسی"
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


def _is_trusted_proxy(peer: str, trusted: tuple[str, ...]) -> bool:
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for entry in trusted:
        try:
            if "/" in entry:
                if peer_ip in ipaddress.ip_network(entry, strict=False):
                    return True
            elif peer_ip == ipaddress.ip_address(entry):
                return True
        except ValueError:
            continue
    return False


def client_ip(request: Request) -> str:
    """IP واقعی کلاینت؛ X-Forwarded-For فقط از پروکسی مطمئن پذیرفته می‌شود."""
    peer = request.client.host if request.client else "unknown"
    trusted: tuple[str, ...] = getattr(request.app.state.settings, "trusted_proxies", ())
    if trusted and _is_trusted_proxy(peer, trusted):
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        # از راست زنجیره برگرد: اولین IP غیرمطمئن، IP واقعی کلاینت است (چپ‌ترین مقدار را کاربر می‌تواند جعل کند).
        for candidate in reversed(parts):
            try:
                ip = ipaddress.ip_address(candidate)
            except ValueError:
                continue
            if not _is_trusted_proxy(str(ip), trusted):
                return str(ip)
        if parts:
            try:
                return str(ipaddress.ip_address(parts[0]))
            except ValueError:
                pass
    return peer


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
    application.state.metrics = ServiceMetrics()
    application.state.store = RetentionStore(cfg.data_dir, cfg.retention_days)
    try:
        application.state.store.purge_expired()
    except OSError:
        logger.warning("purge of expired retained files failed at startup")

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
        if path in {"/", "/healthz", "/admin"} or path.startswith("/api/"):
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
        host = client_ip(request)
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

    async def static_asset(request: Request) -> Response:
        filename, media_type = STATIC_FILES[request.url.path]
        content = (ASSETS_DIR / filename).read_bytes()
        return Response(content=content, media_type=media_type)

    for _static_path in STATIC_FILES:
        application.get(_static_path, include_in_schema=False)(static_asset)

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
        state["brand"] = {"name": BRAND_NAME, "latin": BRAND_LATIN, "tagline": BRAND_TAGLINE}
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
            request.app.state.metrics.record_preview(False)
            return _error(400, str(exc))
        request.app.state.metrics.record_preview(True)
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
        metrics: ServiceMetrics = request.app.state.metrics
        timeout = float(request.app.state.settings.queue_timeout_seconds)
        acquired = await run_in_threadpool(gate.acquire, timeout)
        if not acquired:
            metrics.record_busy()
            return _error(
                429,
                "سرور در حال پردازش درخواست‌های دیگری است؛ صف تبدیل پر شده است، چند لحظه بعد دوباره تلاش کنید.",
                {"Retry-After": "2"},
            )
        started = time.monotonic()
        try:
            output = await run_in_threadpool(
                convert_to_bytes,
                markdown,
                profile=profile,
                settings=settings,
                options=options,
            )
        except (ProfileError, ValueError) as exc:
            metrics.record_convert(False)
            return _error(400, str(exc))
        finally:
            gate.release()
        duration = time.monotonic() - started

        name = safe_filename(payload.get("filename"), "document.md")
        stem = re.sub(r"\.(md|markdown|txt)$", "", name, flags=re.IGNORECASE) or "document"
        download_name = urllib.parse.quote(stem + ".docx")

        # نگه‌داری ۷ روزه برای پاسخگویی قانونی؛ ناموفق‌بودن ذخیره نباید جلوی تحویل خروجی را بگیرد.
        reference_id = ""
        store: RetentionStore = request.app.state.store
        ip_addr = client_ip(request)
        try:
            record = await run_in_threadpool(
                store.save,
                markdown=markdown,
                output=output.data,
                filename=name,
                profile=profile,
                client_ip=ip_addr,
                user_agent=request.headers.get("user-agent", ""),
            )
            reference_id = str(record.get("id", ""))
            metrics.record_retention(True)
            await run_in_threadpool(store.purge_expired)
        except Exception:  # noqa: BLE001 - ذخیرهٔ نگه‌داری نباید خروجی را خراب کند
            metrics.record_retention(False)
            logger.warning("retained copy could not be saved")

        metrics.record_convert(
            True,
            bytes_in=len(markdown.encode("utf-8")),
            bytes_out=len(output.data),
            duration=duration,
        )
        headers = {
            "Content-Disposition": f"attachment; filename=\"document.docx\"; filename*=UTF-8''{download_name}",
            "X-Report": report_header(output.result, max_warnings=MAX_REPORT_WARNINGS),
        }
        if reference_id:
            headers["X-Reference-Id"] = reference_id
        return Response(content=output.data, media_type=DOCX_MIME, headers=headers)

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
        request.app.state.metrics.record_event()
        return Response(status_code=204)

    def require_admin(request: Request) -> None:
        expected: str = request.app.state.settings.admin_token
        if not expected:
            raise HTTPException(status_code=404, detail="پنل مدیریت در این محیط فعال نیست.")
        supplied = request.headers.get("x-admin-token", "")
        if not secrets.compare_digest(supplied, expected):
            raise HTTPException(status_code=403, detail="توکن مدیریت معتبر نیست.")

    @application.get("/admin", include_in_schema=False)
    async def admin_page(request: Request) -> Response:
        if not request.app.state.settings.admin_token:
            raise HTTPException(status_code=404, detail="پنل مدیریت در این محیط فعال نیست.")
        page = (ASSETS_DIR / "admin.html").read_text(encoding="utf-8")
        page = page.replace("{{TOKEN}}", html.escape(request.app.state.token, quote=True))
        return HTMLResponse(page)

    @application.get("/api/admin/status", include_in_schema=False)
    async def admin_status(request: Request) -> JSONResponse:
        require_admin(request)
        cfg: WebSettings = request.app.state.settings
        gate: ConversionGate = request.app.state.gate
        store: RetentionStore = request.app.state.store
        await run_in_threadpool(store.purge_expired)
        snapshot = request.app.state.metrics.snapshot()
        snapshot.update(
            {
                "status": "ok",
                "version": __version__,
                "brand": BRAND_NAME,
                "max_concurrency": cfg.max_concurrency,
                "active_conversions": gate.in_use,
                "rate_limit_per_min": cfg.rate_limit_per_min,
                "queue_timeout_seconds": cfg.queue_timeout_seconds,
                "retention_days": cfg.retention_days,
                "retained_files": store.count(),
                "retained_bytes": store.total_bytes(),
                "profiles": bundled_profiles(),
            }
        )
        return JSONResponse(snapshot)

    @application.get("/api/admin/files", include_in_schema=False)
    async def admin_files(request: Request) -> JSONResponse:
        require_admin(request)
        store: RetentionStore = request.app.state.store
        records = await run_in_threadpool(store.list_records)
        return JSONResponse({"files": records, "count": len(records)})

    @application.delete("/api/admin/files/{file_id}", include_in_schema=False)
    async def admin_delete_file(request: Request, file_id: str) -> Response:
        require_admin(request)
        store: RetentionStore = request.app.state.store
        try:
            deleted = await run_in_threadpool(store.delete, file_id)
        except ValueError:
            return _error(400, "شناسهٔ فایل نامعتبر است.")
        if not deleted:
            return _error(404, "فایل پیدا نشد.")
        return Response(status_code=204)

    @application.post("/api/admin/purge", include_in_schema=False)
    async def admin_purge(request: Request) -> JSONResponse:
        require_admin(request)
        store: RetentionStore = request.app.state.store
        removed = await run_in_threadpool(store.purge_expired)
        return JSONResponse({"removed": removed})

    return application


app = create_app()
