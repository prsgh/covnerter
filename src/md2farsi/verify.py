"""اعتبارسنجی ساختاری فایل docx (لایهٔ دوم پذیرش)."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from . import fonts as fonts_mod
from .style_registry import NUMBERING_IDS, STYLE_BY_ID

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"w": W, "r": R}

RTL_CHARS = set("اآبپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیءأإئۀؤىيكة۰۱۲۳۴۵۶۷۸۹")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""

    def line(self) -> str:
        mark = "✓" if self.ok else "✗"
        return f"{mark} {self.name}" + (f" — {self.detail}" if self.detail else "")


@dataclass
class VerifyResult:
    checks: list[Check] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(name, ok, detail))

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in self.checks],
            "counts": self.counts,
            "warnings": self.warnings,
        }

    def report_text(self) -> str:
        lines = [check.line() for check in self.checks]
        if self.counts:
            lines.append("")
            lines.append("شمارش‌ها: " + "، ".join(f"{k}={v}" for k, v in self.counts.items()))
        if self.warnings:
            lines.append("هشدارها:")
            lines.extend(f"  - {item}" for item in self.warnings)
        lines.append("")
        lines.append("نتیجه: " + ("قبول" if self.ok else "مشکل دارد"))
        return "\n".join(lines)


def _has_rtl_text(text: str) -> bool:
    return any(ch in RTL_CHARS for ch in text)


def _has_latin_letters(text: str) -> bool:
    return any(ch.isascii() and ch.isalpha() for ch in text)


def _run_text(run) -> str:
    return "".join(node.text or "" for node in run.findall("w:t", NS))


def _get_rpr_child(run, tag: str):
    rpr = run.find("w:rPr", NS)
    if rpr is None:
        return None
    return rpr.find(f"w:{tag}", NS)


def _rtl_value(element) -> bool | None:
    if element is None:
        return None
    value = element.get(f"{{{W}}}val")
    if value in (None, "1", "true", "on"):
        return True
    return False


def verify_docx(path: str | Path, *, expected_paragraphs: int | None = None) -> VerifyResult:
    path = Path(path)
    result = VerifyResult()
    if not path.is_file():
        result.add("فایل موجود است", False, str(path))
        return result

    try:
        archive = zipfile.ZipFile(path)
        bad = archive.testzip()
        result.add("بستهٔ docx سالم است", bad is None, bad or "")
        names = set(archive.namelist())
        document_xml = etree.fromstring(archive.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, etree.XMLSyntaxError) as exc:
        result.add("باز کردن بسته", False, str(exc))
        return result

    # --- بخش صفحه
    sect = document_xml.find(".//w:body/w:sectPr", NS)
    result.add(
        "sectPr راست‌به‌چپ است (w:bidi)",
        sect is not None and sect.find("w:bidi", NS) is not None,
    )
    if sect is not None:
        result.add("سایز صفحه تعیین شده (w:pgSz)", sect.find("w:pgSz", NS) is not None)
        result.add("حاشیهٔ صفحه تعیین شده (w:pgMar)", sect.find("w:pgMar", NS) is not None)

    # --- استایل‌ها
    styles_ok = False
    if "word/styles.xml" in names:
        styles = etree.fromstring(archive.read("word/styles.xml"))
        style_issues = []
        for style in styles.findall("w:style", NS):
            if style.get(f"{{{W}}}type") not in (None, "paragraph"):
                continue
            style_id = style.get(f"{{{W}}}styleId") or ""
            spec = STYLE_BY_ID.get(style_id)
            if spec is not None and spec.rtl is False:
                continue
            ppr = style.find("w:pPr", NS)
            bidi = ppr.find("w:bidi", NS) if ppr is not None else None
            if bidi is None or _rtl_value(bidi) is False:
                style_issues.append(style_id)
        result.add(
            "همهٔ استایل‌های پاراگراف w:bidi دارند",
            not style_issues,
            "، ".join(style_issues[:6]),
        )
        defaults = styles.find("w:docDefaults", NS)
        default_rpr = defaults.find("w:rPrDefault/w:rPr", NS) if defaults is not None else None
        result.add(
            "docDefaults شامل w:rtl و lang bidi",
            default_rpr is not None
            and default_rpr.find("w:rtl", NS) is not None
            and (default_rpr.find("w:lang", NS) is not None),
        )
        styles_ok = True
    result.add("styles.xml تولید شده است", styles_ok)

    # --- ران‌ها (پاراگراف‌های LTR صریح، مثلاً بلوک کد، از این قاعده مستثنا هستند)
    runs = document_xml.findall(".//w:r", NS)
    rtl_missing: list[str] = []
    lang_missing = 0
    latin_wrong = 0
    persian_runs = 0
    latin_runs = 0
    for paragraph in document_xml.findall(".//w:p", NS):
        ppr = paragraph.find("w:pPr", NS)
        bidi = ppr.find("w:bidi", NS) if ppr is not None else None
        ltr_paragraph = bidi is not None and bidi.get(f"{{{W}}}val") == "0"
        for run in paragraph.findall(".//w:r", NS):
            text = _run_text(run)
            if not text.strip():
                continue
            rtl_el = _get_rpr_child(run, "rtl")
            lang_el = _get_rpr_child(run, "lang")
            if ltr_paragraph:
                latin_runs += 1
                if _rtl_value(rtl_el) is True:
                    latin_wrong += 1
                continue
            if _has_rtl_text(text):
                persian_runs += 1
                if _rtl_value(rtl_el) is not True:
                    rtl_missing.append(text[:24])
                if lang_el is None or not lang_el.get(f"{{{W}}}bidi"):
                    lang_missing += 1
            elif _has_latin_letters(text):
                latin_runs += 1
                if _rtl_value(rtl_el) is True:
                    latin_wrong += 1
    result.counts.update(
        {"runs": len(runs), "persian_runs": persian_runs, "latin_runs": latin_runs}
    )
    result.add(
        "همهٔ ران‌های فارسی w:rtl دارند",
        not rtl_missing,
        "، ".join(rtl_missing[:3]),
    )
    result.add("همهٔ ران‌های فارسی lang bidi=fa-IR دارند", lang_missing == 0, str(lang_missing))
    result.add("ران‌های لاتین w:rtl=0 دارند", latin_wrong == 0, str(latin_wrong))

    # --- جدول‌ها
    tables = document_xml.findall(".//w:tbl", NS)
    if tables:
        missing = [
            index
            for index, table in enumerate(tables)
            if table.find("w:tblPr/w:bidiVisual", NS) is None
        ]
        result.add(
            "همهٔ جدول‌ها w:bidiVisual دارند",
            not missing,
            "، ".join(str(i + 1) for i in missing),
        )
    result.counts["tables"] = len(tables)

    # --- شماره‌گذاری
    numbering_ok = False
    if "word/numbering.xml" in names:
        numbering = etree.fromstring(archive.read("word/numbering.xml"))
        nums = {num.get(f"{{{W}}}numId") for num in numbering.findall("w:num", NS)}
        numbering_ok = NUMBERING_IDS <= nums
    result.add("numbering.xml با شماره‌های ۱ و ۲", numbering_ok)

    # --- فونت جاسازی‌شده
    font_table = archive.read("word/fontTable.xml") if "word/fontTable.xml" in names else b""
    embedded = []
    if font_table:
        table = etree.fromstring(font_table)
        for tag in ("embedRegular", "embedBold", "embedItalic", "embedBoldItalic"):
            element = table.find(f".//w:{tag}", NS)
            if element is not None:
                embedded.append((tag, element.get(f"{{{W}}}fontKey"), element.get(f"{{{R}}}id")))
    if embedded:
        content_types = archive.read("[Content_Types].xml").decode("utf-8")
        result.add(
            "نوع محتوا برای فونت مبهم‌شده ثبت شده",
            'Extension="odttf"' in content_types,
        )
        rels_ok = "word/_rels/fontTable.xml.rels" in names
        result.add("رابطهٔ پارت‌های فونت وجود دارد", rels_ok)
        valid = True
        detail: list[str] = []
        wanted = {
            "embedRegular": fonts_mod.FONT_PART_NAMES["Regular"],
            "embedBold": fonts_mod.FONT_PART_NAMES["Bold"],
        }
        for tag, _key, _rid in embedded:
            part = wanted.get(tag)
            if not part:
                continue
            if part not in names:
                valid = False
                detail.append(f"پارت {part} نیست")
                continue
            if not _key:
                valid = False
                detail.append("fontKey نیست")
                continue
            data = fonts_mod.deobfuscate(archive.read(part), _key)
            if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO"):
                valid = False
                detail.append(f"{part} امضای TTF ندارد")
        result.add("فونت جاسازی‌شده سالم است", valid, "، ".join(detail))
    else:
        result.warnings.append("فونتی در سند جاسازی نشده است.")
    result.counts["embedded_fonts"] = len(embedded)

    # --- پاراگراف‌ها
    paragraphs = document_xml.findall(".//w:body/w:p", NS)
    result.counts["paragraphs"] = len(paragraphs)
    result.add("سند حداقل یک پاراگراف دارد", len(paragraphs) > 0, str(len(paragraphs)))
    if expected_paragraphs is not None:
        result.add(
            "تعداد پاراگراف با IR می‌خواند",
            len(paragraphs) == expected_paragraphs,
            f"{len(paragraphs)} ≠ {expected_paragraphs}",
        )

    # --- شکست خط
    breaks = document_xml.findall(".//w:br", NS)
    result.counts["breaks"] = len(breaks)
    return result
