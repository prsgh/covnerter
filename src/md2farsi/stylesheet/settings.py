"""???? settings.xml."""
from __future__ import annotations

from ..theme import Profile
from ._common import W_NS, XML_HEAD


def build_settings(profile: Profile, *, embed_fonts: bool, update_fields: bool) -> str:
    parts = [
        '<w:zoom w:percent="100"/>',
        '<w:proofState w:spelling="clean" w:grammar="clean"/>',
        '<w:defaultTabStop w:val="720"/>',
        "<w:characterSpacingControl w:val=\"doNotCompress\"/>",
    ]
    if update_fields:
        parts.append('<w:updateFields w:val="true"/>')
    if embed_fonts:
        parts.append("<w:embedTrueTypeFonts/>")
        parts.append("<w:saveSubsetFonts/>")
    parts.append(
        '<w:compat><w:compatSetting w:name="compatibilityMode" '
        'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
    )
    parts.append('<w:themeFontLang w:val="en-US" w:bidi="fa-IR"/>')
    parts.append(
        '<w:clrSchemeMapping w:bg1="light1" w:t1="dark1" w:bg2="light2" w:t2="dark2" '
        'w:accent1="accent1" w:accent2="accent2" w:accent3="accent3" w:accent4="accent4" '
        'w:accent5="accent5" w:accent6="accent6" w:hyperlink="hyperlink" '
        'w:followedHyperlink="followedHyperlink"/>'
    )
    return XML_HEAD + f"<w:settings {W_NS}>{''.join(parts)}</w:settings>"
