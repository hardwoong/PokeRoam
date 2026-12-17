"""Lightweight Korean / English localization helper for PokeRoam Windows."""
from __future__ import annotations

import ctypes
import locale
import sys

_current_language: str = "system"  # "system" | "ko" | "en"


def set_language(lang: str) -> None:
    global _current_language
    if lang in ("system", "ko", "en"):
        _current_language = lang
    else:
        _current_language = "system"


def get_language() -> str:
    return _current_language


def _system_is_korean() -> bool:
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            # Primary language ID 0x12 = Korean
            return (lang_id & 0xFF) == 0x12
        except Exception:
            pass
    try:
        loc = locale.getlocale()[0] or ""
        return loc.lower().startswith("ko")
    except Exception:
        return False


def is_english() -> bool:
    if _current_language == "ko":
        return False
    if _current_language == "en":
        return True
    return not _system_is_korean()


def L(ko: str, en: str) -> str:
    return en if is_english() else ko
