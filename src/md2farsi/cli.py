"""رابط خط فرمان md2farsi."""

from __future__ import annotations

import argparse
import glob
import os
import subprocess
import sys
from pathlib import Path

from . import __version__, convert
from . import fonts as fonts_mod
from .theme import (
    FROZEN,
    RESOURCE_ROOT,
    ProfileError,
    available_profiles,
    write_default_profile,
)
from .verify import verify_docx

TOOLS_DIR = RESOURCE_ROOT / "tools"
SUBCOMMANDS = ("convert", "profiles", "fonts", "verify", "gui")


def _fail(message: str, code: int = 2) -> int:
    print(f"خطا: {message}", file=sys.stderr)
    return code


def _expand_inputs(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    for pattern in patterns:
        if any(ch in pattern for ch in "*?["):
            matches = sorted(glob.glob(pattern))
            if not matches:
                raise FileNotFoundError(f"فایلی با الگوی «{pattern}» پیدا نشد")
            paths.extend(Path(item) for item in matches)
        else:
            paths.append(Path(pattern))
    return paths


def _open_file(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def _export_pdf(docx_path: Path) -> Path:
    script = TOOLS_DIR / "export_pdf.ps1"
    if not script.is_file():
        raise FileNotFoundError(f"اسکریپت پیدا نشد: {script}")
    if not sys.platform.startswith("win"):
        raise RuntimeError("خروجی PDF با Word فقط روی ویندوز ممکن است")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Docx",
            str(docx_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "تبدیل به PDF ناموفق بود")
    pdf_path = docx_path.with_suffix(".pdf")
    if not pdf_path.is_file():
        raise RuntimeError("Word فایل PDF را نساخت")
    return pdf_path


def cmd_convert(args: argparse.Namespace) -> int:
    try:
        sources = _expand_inputs(args.sources)
    except FileNotFoundError as exc:
        return _fail(str(exc))

    options = {
        "embed_fonts": not args.no_embed_fonts,
        "cover": args.cover,
        "toc": args.toc,
        "verify": args.verify,
    }
    if args.digits:
        options["digits"] = args.digits
    if args.zwnj:
        options["zwnj"] = args.zwnj

    if args.output and len(sources) > 1:
        return _fail("با چند فایل ورودی از --outdir استفاده کنید، نه -o")

    failures = 0
    reports: list[str] = []
    for source in sources:
        if args.output:
            destination = Path(args.output)
        elif args.outdir:
            destination = Path(args.outdir) / source.with_suffix(".docx").name
        else:
            destination = source.with_suffix(".docx")
        try:
            result = convert(
                source,
                destination,
                profile=args.profile,
                reference_docx=args.reference_docx,
                options=options,
            )
        except (FileNotFoundError, ValueError, PermissionError, ProfileError, RuntimeError) as exc:
            print(f"خطا در «{source.name}»: {exc}", file=sys.stderr)
            failures += 1
            continue

        print(f"ساخته شد: {result.docx_path}")
        if result.warnings:
            for warning in result.warnings:
                print(f"  هشدار: {warning}")
        text = result.report_text()
        reports.append(f"### {source.name}\n{text}")
        if args.report:
            if args.report == "-":
                print()
                print(text)
            else:
                Path(args.report).write_text("\n\n".join(reports), encoding="utf-8")

        if args.verify and result.docx_path:
            verification = verify_docx(result.docx_path)
            print(verification.report_text())
            if not verification.ok:
                failures += 1

        if args.open and result.docx_path:
            _open_file(result.docx_path)
        if args.pdf and result.docx_path:
            try:
                pdf = _export_pdf(result.docx_path)
                print(f"PDF: {pdf}")
            except RuntimeError as exc:
                print(f"هشدار: {exc}", file=sys.stderr)

    return 1 if failures else 0


def cmd_profiles(args: argparse.Namespace) -> int:
    if args.action == "list":
        names = available_profiles()
        print("پروفایل‌های آماده:")
        for name in names:
            print(f"  - {name}")
        if not names:
            print("  (هیچ پروفایلی یافت نشد؛ پروفایل پیش‌فرض داخلی استفاده می‌شود)")
        return 0
    if args.action == "init-profile":
        target = write_default_profile(Path(args.path))
        print(f"پروفایل نمونه ساخته شد: {target}")
        print("آن را ویرایش کنید و با --profile مسیر فایل را بدهید.")
        return 0
    print("استفاده: md2farsi profiles list | init-profile my.toml", file=sys.stderr)
    return 2


def cmd_fonts(args: argparse.Namespace) -> int:
    if args.action == "where":
        print(fonts_mod.font_cache_dir())
        return 0
    if args.action == "fetch":
        try:
            files = fonts_mod.fetch_fonts(fonts_mod.DEFAULT_VARIANTS)
        except RuntimeError as exc:
            return _fail(f"دریافت فونت ناموفق بود: {exc}")
        for variant, path in sorted(files.files.items()):
            print(f"{variant}: {path}")
        return 0
    if args.action == "install":
        print("نصب فونت در ویندوز خارج از مسیر خودکار این ابزار است.")
        print("این فایل‌ها را باز کنید و روی Install بزنید (یا در پوشهٔ فونت‌های کاربر کپی کنید):")
        for variant in fonts_mod.DEFAULT_VARIANTS:
            font_path = fonts_mod.find_font(f"Vazirmatn-{variant}.ttf")
            if font_path is not None:
                print(f"  {font_path}")
        print("بدون نصب هم سند درست دیده می‌شود، چون فونت درون فایل جاسازی می‌شود.")
        return 0
    print("استفاده: md2farsi fonts fetch | install | where", file=sys.stderr)
    return 2


def cmd_verify(args: argparse.Namespace) -> int:
    path = Path(args.docx)
    if not path.is_file():
        return _fail(f"فایل پیدا نشد: {path}")
    result = verify_docx(path)
    print(result.report_text())
    if args.word:
        script = TOOLS_DIR / "verify_word.ps1"
        if not script.is_file():
            print(f"اسکریپت Word پیدا نشد: {script}", file=sys.stderr)
            return 2
        if not sys.platform.startswith("win"):
            print("بررسی با Word فقط روی ویندوز ممکن است.", file=sys.stderr)
            return 2
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-Docx",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        print(completed.stdout)
        if completed.stderr:
            print(completed.stderr, file=sys.stderr)
        if completed.returncode != 0:
            return completed.returncode
    return 0 if result.ok else 1


def cmd_gui(args: argparse.Namespace) -> int:
    from .gui import serve

    return serve(port=args.port, open_browser=not args.no_browser)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2farsi",
        description="تبدیل مارک‌داون به Word فارسی با راست‌به‌چپ و فونت درست",
    )
    parser.add_argument("--version", action="version", version=f"md2farsi {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    convert_parser = subparsers.add_parser("convert", help="تبدیل فایل مارک‌داون به docx")
    convert_parser.add_argument("sources", nargs="+", help="فایل یا الگوی ورودی")
    convert_parser.add_argument("-o", "--output", help="مسیر فایل خروجی")
    convert_parser.add_argument("--outdir", help="پوشهٔ خروجی برای چند فایل")
    convert_parser.add_argument("--profile", default="default", help="نام یا مسیر پروفایل")
    convert_parser.add_argument("--reference-docx", dest="reference_docx", help="سند مرجع برای استایل")
    convert_parser.add_argument("--digits", choices=["persian", "latn"], help="نوع ارقام")
    convert_parser.add_argument("--zwnj", choices=["off", "safe", "full"], help="سطح نیم‌فاصله")
    convert_parser.add_argument("--no-embed-fonts", action="store_true", help="جاسازی نکردن فونت")
    convert_parser.add_argument("--cover", action="store_true", help="صفحهٔ عنوان")
    convert_parser.add_argument("--toc", action="store_true", help="فهرست مطالب")
    convert_parser.add_argument("--open", action="store_true", help="باز کردن خروجی در Word")
    convert_parser.add_argument("--pdf", action="store_true", help="ساخت PDF با Word")
    convert_parser.add_argument("--report", help="نوشتن گزارش در فایل ('-' برای چاپ)")
    convert_parser.add_argument("--verify", action="store_true", help="اعتبارسنجی خروجی")
    convert_parser.set_defaults(func=cmd_convert)

    profiles_parser = subparsers.add_parser("profiles", help="مدیریت پروفایل‌ها")
    profiles_sub = profiles_parser.add_subparsers(dest="action", required=True)
    profiles_sub.add_parser("list", help="فهرست پروفایل‌ها")
    init_parser = profiles_sub.add_parser("init-profile", help="ساخت پروفایل نمونه")
    init_parser.add_argument("path", nargs="?", default="my.toml")
    profiles_parser.set_defaults(func=cmd_profiles)

    fonts_parser = subparsers.add_parser("fonts", help="مدیریت فونت وزیرمتن")
    fonts_sub = fonts_parser.add_subparsers(dest="action", required=True)
    fonts_sub.add_parser("fetch", help="دریافت فونت‌ها")
    fonts_sub.add_parser("install", help="راهنمای نصب فونت در ویندوز")
    fonts_sub.add_parser("where", help="مسیر کش فونت")
    fonts_parser.set_defaults(func=cmd_fonts)

    verify_parser = subparsers.add_parser("verify", help="اعتبارسنجی ساختاری docx")
    verify_parser.add_argument("docx")
    verify_parser.add_argument("--word", action="store_true", help="بررسی با Word COM")
    verify_parser.set_defaults(func=cmd_verify)

    gui_parser = subparsers.add_parser("gui", help="رابط وب محلی")
    gui_parser.add_argument("--port", type=int, default=8765)
    gui_parser.add_argument("--no-browser", action="store_true")
    gui_parser.set_defaults(func=cmd_gui)

    return parser


def _configure_io() -> None:
    """کنسول ویندوز پیش‌فرض cp1252 است و چاپ فارسی را می‌شکند."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _frozen_entry(argv: list[str]) -> int:
    """حالت دوبار کلیک روی exe: بدون ورودی رابط وب، با فایل تبدیل و باز کردن.

    فایل‌ها با کشیدن و رها کردن روی ``md2farsi.exe`` به‌عنوان ورودی می‌رسند.
    """
    if not argv:
        from .gui import serve

        return serve(port=8765, open_browser=True)

    failures = 0
    for item in argv:
        source = Path(item)
        if not source.is_file():
            print(f"فایل پیدا نشد: {source}", file=sys.stderr)
            failures += 1
            continue
        if source.suffix.lower() not in (".md", ".markdown", ".mdown", ".txt"):
            print(f"پسوند پشتیبانی نمی‌شود: {source.name}", file=sys.stderr)
            failures += 1
            continue
        try:
            result = convert(
                source,
                source.with_suffix(".docx"),
                options={"verify": True},
            )
        except (FileNotFoundError, ValueError, PermissionError, ProfileError, RuntimeError) as exc:
            print(f"خطا در «{source.name}»: {exc}", file=sys.stderr)
            failures += 1
            continue
        print(f"ساخته شد: {result.docx_path}")
        for warning in result.warnings:
            print(f"  هشدار: {warning}")
        if result.docx_path is not None:
            _open_file(result.docx_path)

    if failures:
        print("\nبرای بستن این پنجره Enter بزنید…")
        try:
            input()
        except EOFError:
            pass
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    _configure_io()
    argv = list(sys.argv[1:] if argv is None else argv)
    if FROZEN and (not argv or (argv[0] not in SUBCOMMANDS and not argv[0].startswith("-"))):
        return _frozen_entry(argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nمتوقف شد.", file=sys.stderr)
        return 130
    except ProfileError as exc:
        return _fail(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
