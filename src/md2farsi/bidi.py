"""تفکیک متن به ران‌های هم‌جهت و مدیریت علامت‌های bidi.

قواعد:
* نویسه‌های قوی عربی/فارسی ⇒ RTL، حروف لاتین و سایر خط‌ها ⇒ LTR.
* نویسه‌های خنثی (فاصله، نقطه‌گذاری، ارقام) به قطعهٔ جاری می‌چسبند.
* در مرزهای حساس (لاتین چسبیده به فارسی) LRM/RLM درج می‌شود.
* علامت‌های bidi تزریق‌شده پیش از ساخت پاک می‌شوند.
"""

from __future__ import annotations

import re

LRM = "\u200e"
RLM = "\u200f"
ZWNJ = "\u200c"
ZWJ = "\u200d"

BIDI_MARKERS = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"

_RTL_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)

# ارقام و نقطه‌گذاری‌های عربی خنثی هستند
_NEUTRAL_ARABIC = {
    0x060C, 0x061B, 0x061F, 0x0640, 0x0660, 0x0661, 0x0662, 0x0663, 0x0664,
    0x0665, 0x0666, 0x0667, 0x0668, 0x0669, 0x066A, 0x066B, 0x066C, 0x06D4,
    0x06F0, 0x06F1, 0x06F2, 0x06F3, 0x06F4, 0x06F5, 0x06F6, 0x06F7, 0x06F8,
    0x06F9,
}


def strip_markers(text: str) -> str:
    """حذف علامت‌های جهت و ZWJ (علامت‌ها از نو ساخته می‌شوند)."""
    if not text:
        return ""
    return re.sub("[" + BIDI_MARKERS + ZWJ + "]", "", text)


def is_rtl_char(ch: str) -> bool:
    code = ord(ch)
    if 0x200C <= code <= 0x200D:
        return False
    if code in _NEUTRAL_ARABIC:
        return False
    for lo, hi in _RTL_RANGES:
        if lo <= code <= hi:
            return True
    return False


def char_class(ch: str) -> str:
    """R = راست‌به‌چپ، L = چپ‌به‌راست، N = خنثی."""
    code = ord(ch)
    if code in _NEUTRAL_ARABIC:
        return "N"
    if 0x200C <= code <= 0x200D:
        return "N"
    for lo, hi in _RTL_RANGES:
        if lo <= code <= hi:
            return "R"
    if ch.isalpha() or ch.isdigit():
        return "L"
    return "N"


def has_rtl(text: str) -> bool:
    return any(is_rtl_char(ch) for ch in text)


def has_latin_letter(text: str) -> bool:
    return any(ch.isalpha() and not is_rtl_char(ch) for ch in text)


def direction_of(text: str) -> str:
    """جهت غالب متن: 'rtl' یا 'ltr'."""
    cleaned = strip_markers(text or "")
    if not cleaned.strip():
        return "ltr"
    rtl = sum(1 for ch in cleaned if is_rtl_char(ch))
    ltr = sum(1 for ch in cleaned if char_class(ch) == "L" and ch.isalpha())
    return "rtl" if rtl >= ltr else "ltr"


def _guard_chars(text: str) -> str:
    """درج LRM در مرز لاتینِ چسبیده به فارسی (بدون فاصله)."""
    if not text:
        return text
    out = [text[0]]
    for i in range(1, len(text)):
        prev, cur = text[i - 1], text[i]
        prev_cls, cur_cls = char_class(prev), char_class(cur)
        if prev_cls == "R" and cur_cls == "L":
            out.append(LRM)
        elif prev_cls == "L" and cur_cls == "R":
            out.append(LRM)
        out.append(cur)
    return "".join(out)


def split_runs(text: str, *, guard: bool = True) -> list[tuple[str, bool]]:
    """متن را به قطعه‌های هم‌جهت می‌شکند.

    خروجی: فهرستی از (متن، آیا راست‌به‌چپ است).
    """
    text = strip_markers(text or "")
    if not text:
        return []

    segments: list[list] = []  # [text, dir]
    for ch in text:
        cls = char_class(ch)
        if not segments:
            segments.append([ch, None if cls == "N" else cls])
            continue
        cur = segments[-1]
        if cls == "N" or cls == cur[1]:
            cur[0] += ch
        elif cur[1] is None:  # خنثی‌های آغازین به قطعهٔ بعدی می‌پیوندند
            cur[0] += ch
            cur[1] = cls
        else:
            segments.append([ch, cls])

    # قطعهٔ خنثی در ابتدا ⇒ همان جهت قطعهٔ بعدی
    for index, seg in enumerate(segments):
        if seg[1] is None:
            seg[1] = segments[index + 1][1] if index + 1 < len(segments) else "R"

    merged: list[list] = []
    for seg in segments:
        if merged and merged[-1][1] == seg[1]:
            merged[-1][0] += seg[0]
        else:
            merged.append(seg)

    # فاصله‌های چسبیده به ران لاتین باید در بافت راست‌به‌چپ بمانند، وگرنه
    # در Word فاصله میان واژهٔ لاتین و فارسی حذف می‌شود («همچنانWord»).
    detached: list[list] = []
    for seg_text, direction in merged:
        if direction != "L":
            detached.append([seg_text, direction])
            continue
        core = seg_text.strip(" \t\u00a0")
        if not core:
            detached.append([seg_text, "R"])
            continue
        leading = seg_text[: len(seg_text) - len(seg_text.lstrip(" \t\u00a0"))]
        trailing = seg_text[len(seg_text.rstrip(" \t\u00a0")):]
        if leading:
            detached.append([leading, "R"])
        detached.append([core, "L"])
        if trailing:
            detached.append([trailing, "R"])

    merged = []
    for seg in detached:
        if merged and merged[-1][1] == seg[1]:
            merged[-1][0] += seg[0]
        else:
            merged.append(seg)

    # جفت‌های پرانتز/گیومه که به متن لاتین چسبیده‌اند باید یک واحد LTR باشند؛
    # وگرنه Word پرانتز را آینه می‌کند و جای آن به‌هم می‌ریزد.
    _pull_brackets(merged)

    runs: list[tuple[str, bool]] = []
    for index, (seg_text, direction) in enumerate(merged):
        is_rtl = direction == "R"
        if guard and not is_rtl and seg_text.strip():
            prev_char = merged[index - 1][0][-1] if index > 0 else ""
            next_char = merged[index + 1][0][0] if index + 1 < len(merged) else ""
            if prev_char and char_class(prev_char) == "R":
                seg_text = LRM + seg_text
            if next_char and char_class(next_char) == "R":
                seg_text = seg_text + LRM
        runs.append((seg_text, is_rtl))
    return runs


OPENERS = "([{«<\u201c"
CLOSERS = ")]}»>\u201d"


def _pull_brackets(segments: list[list]) -> None:
    for index, seg in enumerate(segments):
        if seg[1] != "L":
            continue
        if index > 0 and segments[index - 1][1] == "R":
            previous = segments[index - 1]
            stripped = previous[0].rstrip(OPENERS)
            moved = previous[0][len(stripped):]
            if moved:
                previous[0] = stripped
                seg[0] = moved + seg[0]
        if index + 1 < len(segments) and segments[index + 1][1] == "R":
            following = segments[index + 1]
            stripped = following[0].lstrip(CLOSERS)
            moved = following[0][: len(following[0]) - len(stripped)]
            if moved:
                following[0] = stripped
                seg[0] = seg[0] + moved



def is_persian_only(text: str) -> bool:
    return has_rtl(text) and not has_latin_letter(text)
