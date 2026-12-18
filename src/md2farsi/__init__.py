"""رابط عمومی بستهٔ md2farsi."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import builder as builder_mod
from . import ir
from . import package as package_mod
from . import verify as verify_mod
from .diagnostics import WarningItem
from .ir import Document
from .md_parse import parse_markdown
from .options import ConvertOptions
from .theme import Profile, ProfileError, load_profile

__all__ = [
    "ConversionResult",
    "convert",
    "convert_text",
    "load_profile",
    "ProfileError",
    "Profile",
]

__version__ = "2.1.0"


@dataclass
class ConversionResult:
    docx_path: Path | None = None
    report: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    warning_items: list[WarningItem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.docx_path is not None and self.docx_path.exists()

    def report_text(self) -> str:
        lines = [
            "گزارش تبدیل md2farsi",
            "=" * 40,
            f"خروجی: {self.docx_path}",
        ]
        stats = self.report.get("blocks", {})
        if stats:
            lines.append("بلوک‌ها: " + "، ".join(f"{key}={value}" for key, value in stats.items()))
        norm = self.report.get("normalize", {})
        if norm:
            lines.append("پاک‌سازی: " + "، ".join(f"{key}={value}" for key, value in norm.items()))
            samples = self.report.get("normalize_samples", [])
            if samples:
                lines.append("نمونه‌ها: " + "، ".join(samples))
        lines.append(
            "جاسازی فونت: " + ("بله" if self.report.get("embedded_fonts") else "خیر")
        )
        if self.report.get("paragraphs") is not None:
            lines.append(f"پاراگراف‌های Word: {self.report['paragraphs']}")
        if self.report.get("tables") is not None:
            lines.append(f"جدول‌ها: {self.report['tables']}")
        if self.warnings:
            lines.append("")
            lines.append("هشدارها:")
            lines.extend(f"  - {item}" for item in self.warnings)
        else:
            lines.append("هشدار: ندارد.")
        return "\n".join(lines)


_BLOCK_NAMES: tuple[tuple[type, str], ...] = (
    (ir.Heading, "heading"),
    (ir.Paragraph, "paragraph"),
    (ir.CodeBlock, "code"),
    (ir.ListBlock, "list"),
    (ir.Quote, "quote"),
    (ir.Table, "table"),
    (ir.Rule, "rule"),
    (ir.ImageBlock, "image"),
    (ir.Footnotes, "footnotes"),
)


def _block_counts(document: Document) -> dict[str, int]:
    counts: dict[str, int] = {}
    for block in ir.iter_blocks(document.blocks):
        for block_type, name in _BLOCK_NAMES:
            if isinstance(block, block_type):
                counts[name] = counts.get(name, 0) + 1
                break
    return counts


def _prepare_options(options: ConvertOptions | Mapping[str, Any] | None) -> ConvertOptions:
    return ConvertOptions.from_mapping(options)


def convert_text(
    markdown_text: str,
    dst: str | Path,
    *,
    profile: str | Path | Profile = "default",
    reference_docx: str | Path | None = None,
    options: ConvertOptions | Mapping[str, Any] | None = None,
    base_dir: str | Path | None = None,
) -> ConversionResult:
    """متن مارک‌داون را به docx تبدیل می‌کند (بدون خواندن فایل منبع)."""
    opts = _prepare_options(options)
    opts_map = opts.to_mapping()
    profile_obj = profile if isinstance(profile, Profile) else load_profile(profile)
    dst_path = Path(dst)
    if dst_path.suffix.lower() != ".docx":
        dst_path = dst_path.with_suffix(".docx")

    document = parse_markdown(markdown_text)
    base = Path(base_dir) if base_dir else Path.cwd()
    base_doc = None
    temp_reference = None

    try:
        if reference_docx:
            reference_path = Path(reference_docx)
            if not reference_path.is_file():
                raise FileNotFoundError(f"فایل مرجع پیدا نشد: {reference_path}")
            from docx import Document as DocxDocument

            base_doc = DocxDocument(str(reference_path))
            body = base_doc.element.body
            from docx.oxml.ns import qn

            for child in list(body):
                if child.tag != qn("w:sectPr"):
                    body.remove(child)

        builder = builder_mod.DocBuilder(
            profile_obj, base_dir=base, options=opts_map, base_document=base_doc
        )
        docx = builder.build(document)

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(suffix=".docx", dir=str(dst_path.parent))
        import os

        os.close(fd)
        temp_path = Path(temp_name)
        try:
            docx.save(str(temp_path))
            info = package_mod.finalize(
                temp_path,
                profile=profile_obj,
                title=document.title,
                author=document.author,
                subject=document.subtitle,
                embed_fonts=opts.embed_fonts,
                update_fields=bool(opts.toc or profile_obj.get("toc.enabled", False)),
                reference=bool(reference_docx),
                warnings=builder.warnings,
                warning_items=builder.warning_items,
            )
            if package_mod.is_open_in_word(dst_path):
                raise PermissionError(
                    f"فایل «{dst_path.name}» در Word باز است. آن را ببندید یا نام دیگری بدهید."
                )
            shutil.move(str(temp_path), str(dst_path))
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)

        report = {
            "blocks": _block_counts(document),
            "normalize": builder.norm_counts,
            "normalize_samples": builder.norm_samples,
            "embedded_fonts": info.get("embedded_fonts", False),
            "profile": profile_obj.name,
            "warnings": [item.to_dict() for item in builder.warning_items],
        }
        if opts.verify:
            verification = verify_mod.verify_docx(dst_path)
            report["verify"] = verification.to_dict()
        return ConversionResult(
            docx_path=dst_path,
            report=report,
            warnings=list(builder.warnings),
            warning_items=list(builder.warning_items),
        )
    finally:
        if temp_reference and Path(temp_reference).exists():
            Path(temp_reference).unlink(missing_ok=True)


def convert(
    src: str | Path,
    dst: str | Path | None = None,
    *,
    profile: str | Path | Profile = "default",
    reference_docx: str | Path | None = None,
    options: ConvertOptions | Mapping[str, Any] | None = None,
) -> ConversionResult:
    """تبدیل فایل مارک‌داون به docx.

    ``options`` می‌تواند ``ConvertOptions`` یا دیکشنری با کلیدهای
    ``embed_fonts``, ``digits``, ``zwnj``, ``cover``, ``toc``, ``verify`` و
    ``restrict_assets`` باشد.
    """
    src_path = Path(src)
    if not src_path.is_file():
        raise FileNotFoundError(f"فایل ورودی پیدا نشد: {src_path}")
    try:
        text = src_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"خواندن «{src_path.name}» ممکن نشد؛ فایل باید UTF-8 باشد."
        ) from exc
    dst_path = Path(dst) if dst else src_path.with_suffix(".docx")
    return convert_text(
        text,
        dst_path,
        profile=profile,
        reference_docx=reference_docx,
        options=options,
        base_dir=src_path.parent,
    )
