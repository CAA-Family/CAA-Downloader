# -*- coding: utf-8 -*-
"""Translation manager with explicit static imports (PyInstaller-friendly)."""

from caa_downloader.i18n.fa import _FA
from caa_downloader.i18n.tr import _TR
from caa_downloader.i18n.az import _AZ

SUPPORTED_LANGS = {
    "en": {"name": "English", "rtl": False},
    "fa": {"name": "فارسی", "rtl": True},
    "tr": {"name": "Türkçe", "rtl": False},
    "az": {"name": "Azərbaycanca", "rtl": False},
}

_LANG_DATA = {"fa": _FA, "tr": _TR, "az": _AZ}  # en = identity (keys ARE the English strings)


class Translations:
    def __init__(self, lang: str):
        self.lang = lang if lang in SUPPORTED_LANGS else "en"

    def tr(self, key: str) -> str:
        d = _LANG_DATA.get(self.lang)
        if d:
            return d.get(key, key)
        return key


__all__ = ["SUPPORTED_LANGS", "_FA", "_TR", "_AZ", "_LANG_DATA", "Translations"]
