"""تبدیل IR به HTML امن برای پیش‌نمایش زنده (مستقل از سرور وب)."""

from __future__ import annotations

import html
import re
from urllib.parse import urlsplit

from . import ir
from .theme import Profile, load_profile

_SAFE_LINK_SCHEMES = {"http", "https", "mailto"}


def _safe_href(url: str | None) -> str:
    """فقط پیوندهای امن را برمی‌گرداند؛ طرح‌های خطرناک مثل javascript رد می‌شوند."""
    raw = (url or "").strip()
    if not raw:
        return ""
    cleaned = re.sub(r"[\x00-\x20\x7f]+", "", raw)
    parsed = urlsplit(cleaned)
    if parsed.scheme and parsed.scheme.lower() not in _SAFE_LINK_SCHEMES:
        return "#"
    return cleaned


def _inlines_html(inlines: list[ir.Inline]) -> str:
    out: list[str] = []
    for inline in inlines:
        if inline.kind == "image":
            alt = html.escape(inline.alt or inline.src or "")
            out.append(f'<span class="missing-image">[تصویر: {alt}]</span>')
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
            href = html.escape(_safe_href(inline.link))
            text = f'<a href="{href}" target="_blank" rel="noopener noreferrer">{text}</a>'
        out.append(text)
    return "".join(out)


def _render_list(block: ir.ListBlock, depth: int = 0) -> str:
    tag = "ol" if block.ordered else "ul"
    items = []
    for item in block.items:
        inner = []
        for sub in item:
            if isinstance(sub, ir.ListBlock):
                inner.append(_render_list(sub, depth + 1))
            elif isinstance(sub, ir.Paragraph):
                inner.append(_inlines_html(sub.inlines))
            else:
                inner.append(_render_block(sub))
        items.append(f"<li>{''.join(inner)}</li>")
    return f"<{tag}>{''.join(items)}</{tag}>"


def _render_block(block: ir.Block) -> str:
    if isinstance(block, ir.Heading):
        level = max(1, min(6, block.level))
        return f"<h{level}>{_inlines_html(block.inlines)}</h{level}>"
    if isinstance(block, ir.Paragraph):
        return f"<p>{_inlines_html(block.inlines)}</p>"
    if isinstance(block, ir.CodeBlock):
        return f"<pre><code>{html.escape(block.text)}</code></pre>"
    if isinstance(block, ir.ListBlock):
        return _render_list(block)
    if isinstance(block, ir.Quote):
        return "<blockquote>" + "".join(_render_block(sub) for sub in block.blocks) + "</blockquote>"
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
        alt = html.escape(block.alt or block.src or "")
        return (
            f'<p class="figure"><span class="missing-image">[تصویر: {alt}]</span>'
            f"<br><small>{html.escape(block.alt)}</small></p>"
        )
    if isinstance(block, ir.Footnotes):
        items = "".join(f"<li>{_inlines_html(inlines)}</li>" for _, inlines in block.items)
        return f"<h2>پی‌نوشت‌ها</h2><ol class='footnotes'>{items}</ol>"
    return ""


def _css_font(name: str) -> str:
    """نام فونت را برای درج امن در CSS تمیز می‌کند."""
    cleaned = "".join(ch for ch in str(name) if ch not in "'\";{}<>\\")
    return cleaned.strip() or "Vazirmatn"


def preview_css(profile: Profile) -> str:
    rules = [
        f".preview-doc{{font-family:'{_css_font(profile.style_font('body'))}', Tahoma, sans-serif;}}",
    ]
    for level in range(1, 7):
        rules.append(
            f".preview-doc h{level}{{font-family:'{_css_font(profile.style_font(f'h{level}'))}', Tahoma, sans-serif;}}"
        )
    rules.append(
        f".preview-doc blockquote{{font-family:'{_css_font(profile.style_font('quote'))}', Tahoma, sans-serif;}}"
    )
    rules.append(
        f".preview-doc table{{font-family:'{_css_font(profile.style_font('table'))}', Tahoma, sans-serif;}}"
    )
    rules.append(
        f".preview-doc pre, .preview-doc code{{font-family:'{_css_font(profile.style_font('code'))}', monospace;}}"
    )
    rules.append(
        f".preview-doc ul, .preview-doc ol{{font-family:'{_css_font(profile.style_font('list'))}', Tahoma, sans-serif;}}"
    )
    rules.append(
        f".preview-doc figcaption, .preview-doc small{{font-family:'{_css_font(profile.style_font('caption'))}', Tahoma, sans-serif;}}"
    )
    return "".join(rules)


def render_html(document: ir.Document, profile: Profile | None = None) -> str:
    profile = profile or load_profile("default")
    blocks = "\n".join(_render_block(block) for block in document.blocks)
    body = blocks or "<p class='empty'>متنی برای پیش‌نمایش نیست.</p>"
    size = profile.body_size
    line = profile.line_spacing
    return (
        f"<style>{preview_css(profile)}</style>"
        f'<div class="preview-doc" dir="rtl" style="font-size:{size}pt;line-height:{line};">{body}</div>'
    )
