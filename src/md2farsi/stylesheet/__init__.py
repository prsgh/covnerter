"""???? styles.xml? numbering.xml ? settings.xml ?? ???????."""
from __future__ import annotations

from ._common import R_NS, W_NS, XML_HEAD
from .numbering import build_numbering
from .reference import patch_styles_rtl
from .settings import build_settings
from .styles import _font_rpr, build_styles, role_for_style

__all__ = [
    "R_NS",
    "W_NS",
    "XML_HEAD",
    "_font_rpr",
    "build_numbering",
    "build_settings",
    "build_styles",
    "patch_styles_rtl",
    "role_for_style",
]
