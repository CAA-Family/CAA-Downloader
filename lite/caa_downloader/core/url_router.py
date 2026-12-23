# -*- coding: utf-8 -*-
"""Direct HTTP/HTTPS URL classification helpers for CAA Downloader Lite."""

from functools import lru_cache
import os
from typing import Optional
from urllib.parse import unquote, urlparse

from caa_downloader.constants import DIRECT_FILE_EXTENSIONS, FILE_CATEGORIES


def extract_hostname(url: str) -> str:
    if not url:
        return ""
    try:
        host = urlparse(url.strip()).hostname or ""
        return host.lower().rstrip(".")
    except Exception:
        return ""


def url_filename(url: str) -> str:
    if not url:
        return ""
    try:
        path = unquote(urlparse(url.strip()).path or "")
        return os.path.basename(path.rstrip("/"))
    except Exception:
        return ""


def _clean_ext(name_or_path: str) -> str:
    if not name_or_path:
        return ""
    s = name_or_path.strip()
    if "://" in s:
        s = url_filename(s)
    base = os.path.basename(s.replace("\\", "/"))
    for temp_ext in (".part", ".tmp"):
        if base.lower().endswith(temp_ext):
            base = base[: -len(temp_ext)]
    return os.path.splitext(base)[1].lower()


def url_extension(url: str) -> str:
    return _clean_ext(url_filename(url))


def category_from_mime(mime_type: str) -> Optional[str]:
    m = (mime_type or "").split(";", 1)[0].strip().lower()
    if not m:
        return None
    if m.startswith(("video/", "audio/")):
        return "video"
    if any(k in m for k in ("zip", "rar", "7z", "tar", "gzip", "bzip", "xz", "compressed", "iso9660", "archive")):
        return "compressed"
    if any(k in m for k in ("msdownload", "x-msi", "android.package-archive", "x-executable", "x-dosexec")):
        return "software"
    if m in ("application/pdf", "application/msword", "application/rtf") or m.startswith("text/") or "officedocument" in m:
        return "documents"
    return None


@lru_cache(maxsize=8192)
def classify_file_category(path: str = "", title: str = "", url: str = "", mime: str = "", engine: str = "") -> str:
    for candidate in (path, title, url):
        ext = _clean_ext(candidate)
        if not ext:
            continue
        for cat, exts in FILE_CATEGORIES.items():
            if ext in exts:
                return cat
        if ext in DIRECT_FILE_EXTENSIONS:
            return "other"
    mime_cat = category_from_mime(mime)
    if mime_cat:
        return mime_cat
    return "other"


def decide_engine(url: str, mime: str = "", content_disposition: str = "") -> str:
    return "direct"
