"""پاک‌سازی متن فارسی در سه لایه: نویسه‌ها، نیم‌فاصله و ارقام.

هیچ لایه‌ای روی کد، لینک یا مسیر فایل اجرا نمی‌شود؛ فراخواننده مسئول
کنار گذاشتن آن‌هاست.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ASCII_DIGITS = "0123456789"

ZWNJ = "\u200c"

_CHAR_MAP = {
    "ي": "ی",
    "ى": "ی",
    "ك": "ک",
    "ة": "ه",
    "ۀ": "ه",
    "أ": "ا",
    "إ": "ا",
    "ؤ": "و",
    "\u0640": "",  # کشیده
}

_URL_RE = re.compile(r"(?:https?://|ftp://|www\.)\S+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+\w")
_VERSION_RE = re.compile(r"(?<![\w.])v?\d+(?:\.\d+){1,}(?![\w])")

_PROTECT_OPEN = "\ue000"
_PROTECT_CLOSE = "\ue001"

# استثناهای پیشوند «می/نمی»
_MI_EXCEPTIONS = {
    "میدان", "میدانی", "میلیون", "میلیارد", "میز", "میزان", "میل", "میلاد",
    "میان", "میانه", "میراث", "میوه", "میگو", "میهن", "میکا", "میم", "مینا",
    "میکروسکوپ", "میدانیم", "میرا", "میخانه", "میزبان", "میزبانی",
}

# استثناهای پسوند «ها/های/هایی/ترین»
_HA_EXCEPTIONS = {
    "تنها", "گاها", "بها", "رها", "شها", "اکنها", "آنها", "اینها", "بیشتر",
}

_TR_PREFIX_HINTS = ("به",)

_PERSIAN_LETTER = "\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF"
_WORD_RE = re.compile("[" + _PERSIAN_LETTER + "]+")


@dataclass
class NormalizeResult:
    text: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    samples: list[str] = field(default_factory=list)

    def note(self, key: str, sample: str) -> None:
        self.counts[key] = self.counts.get(key, 0) + 1
        if sample and len(self.samples) < 12:
            self.samples.append(sample)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


class _Guard:
    """نگه‌داشتن بخش‌هایی که نباید تغییر کنند (URL، ایمیل، شمارهٔ نسخه)."""

    def __init__(self) -> None:
        self.items: list[str] = []

    def protect(self, text: str) -> str:
        def repl(match: re.Match) -> str:
            self.items.append(match.group(0))
            return f"{_PROTECT_OPEN}{len(self.items) - 1}{_PROTECT_CLOSE}"

        text = _URL_RE.sub(repl, text)
        text = _EMAIL_RE.sub(repl, text)
        text = _VERSION_RE.sub(repl, text)
        return text

    def restore(self, text: str) -> str:
        def repl(match: re.Match) -> str:
            return self.items[int(match.group(1))]

        return re.sub(f"{_PROTECT_OPEN}(\\d+){_PROTECT_CLOSE}", repl, text)


def _has_persian(text: str) -> bool:
    return bool(re.search("[" + _PERSIAN_LETTER + "]", text))


def _layer_chars(text: str, result: NormalizeResult, *, quotes: str) -> str:
    for old, new in _CHAR_MAP.items():
        if old in text:
            result.note("chars", f"{old}→{new}")
            text = text.replace(old, new)

    if "\u200d" in text:
        text = text.replace("\u200d", "")
        result.note("format", "ZWJ حذف شد")

    for index, digit in enumerate(ARABIC_INDIC):
        if digit in text:
            text = text.replace(digit, PERSIAN_DIGITS[index])
            result.note("digits", "ارقام عربی → فارسی")

    if "..." in text:
        text = text.replace("...", "…")
        result.note("punct", "...→…")

    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]{2,}", " ", text)

    if _has_persian(text):
        if re.search("[" + _PERSIAN_LETTER + "][,]", text):
            text = re.sub(r"(?<=[" + _PERSIAN_LETTER + "]),", "،", text)
            result.note("punct", ",→،")
        if re.search("[" + _PERSIAN_LETTER + "][;]", text):
            text = re.sub(r"(?<=[" + _PERSIAN_LETTER + "]);", "؛", text)
            result.note("punct", ";→؛")
        if re.search("[" + _PERSIAN_LETTER + "][?]", text):
            text = re.sub(r"(?<=[" + _PERSIAN_LETTER + "])[?]", "؟", text)
            result.note("punct", "?→؟")

    if quotes == "guillemets":
        text = _fix_quotes(text, result)
    return text


def _fix_quotes(text: str, result: NormalizeResult) -> str:
    if text.count('"') < 2:
        return text
    out: list[str] = []
    opening = True
    for ch in text:
        if ch == '"':
            out.append("«" if opening else "»")
            opening = not opening
        else:
            out.append(ch)
    if not opening:  # گیومهٔ بسته‌نشده ⇒ برگشت به حالت اولیه
        return text
    result.note("punct", '"…"→«…»')
    return "".join(out)


def _zwnj_prefix(text: str, result: NormalizeResult) -> str:
    pattern = re.compile("(?<![" + _PERSIAN_LETTER + ZWNJ + "])(نمی|می)(?=[" + _PERSIAN_LETTER + "]{2,})")

    def repl(match: re.Match) -> str:
        start = match.end()
        word_match = _WORD_RE.match(text, start)
        word = (match.group(1) + word_match.group(0)) if word_match else match.group(1)
        if word in _MI_EXCEPTIONS:
            return match.group(0)
        result.note("zwnj", f"{word[:3]}‌…")
        return match.group(1) + ZWNJ

    return pattern.sub(repl, text)


def _zwnj_suffix(text: str, result: NormalizeResult, *, full: bool) -> str:
    suffixes = ["هایی", "های", "ها", "ترین"] + (["تر"] if full else [])
    for suffix in suffixes:
        pattern = re.compile(
            "(["
            + _PERSIAN_LETTER
            + "]{2,})("
            + suffix
            + ")(?![" 
            + _PERSIAN_LETTER
            + ZWNJ
            + "])"
        )

        def repl(match: re.Match, suffix: str = suffix) -> str:
            word = match.group(1) + suffix
            if word in _HA_EXCEPTIONS:
                return match.group(0)
            if suffix == "تر" and not word.startswith(_TR_PREFIX_HINTS):
                return match.group(0)
            result.note("zwnj", f"{word[:5]}‌…")
            return match.group(1) + ZWNJ + suffix

        text = pattern.sub(repl, text)
    return text


def _layer_digits(text: str, result: NormalizeResult, *, target: str) -> str:
    if target == "latn":
        changed = False
        for index, digit in enumerate(PERSIAN_DIGITS):
            if digit in text:
                text = text.replace(digit, ASCII_DIGITS[index])
                changed = True
        if changed:
            result.note("digits", "ارقام فارسی → لاتین")
        return text

    if not _has_persian(text) or not re.search("[0-9]", text):
        return text

    def repl(match: re.Match) -> str:
        before = text[match.start() - 1] if match.start() > 0 else ""
        after = text[match.end()] if match.end() < len(text) else ""
        if (before.isascii() and before.isalpha()) or (after.isascii() and after.isalpha()):
            return match.group(0)  # چسبیده به لاتین ⇒ دست نزن
        return "".join(PERSIAN_DIGITS[ASCII_DIGITS.index(ch)] for ch in match.group(0))

    new_text = re.sub(r"[0-9]+", repl, text)
    if new_text != text:
        result.note("digits", "ارقام لاتین → فارسی")
    return new_text


def normalize_text(
    text: str,
    *,
    canonical: bool = True,
    zwnj: str = "safe",
    digits: str = "persian",
    quotes: str = "guillemets",
) -> NormalizeResult:
    """پاک‌سازی متن؛ ``digits``/``zwnj`` می‌توانند ``off`` باشند."""
    result = NormalizeResult(text=text)
    if not text:
        return result

    guard = _Guard()
    body = guard.protect(text)

    if canonical:
        body = _layer_chars(body, result, quotes=quotes)
    if zwnj in ("safe", "full") and _has_persian(body):
        body = _zwnj_prefix(body, result)
        body = _zwnj_suffix(body, result, full=(zwnj == "full"))
    if digits in ("persian", "latn"):
        body = _layer_digits(body, result, target=digits)

    result.text = guard.restore(body)
    return result
