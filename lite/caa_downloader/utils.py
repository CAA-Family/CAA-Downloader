# -*- coding: utf-8 -*-
"""General-purpose formatting, URL, filename, and proxy utilities."""

import math
import os
import re
import sys
from typing import Any, Dict, Optional
from urllib.parse import unquote


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    """Remove terminal ANSI color/CSI escape sequences from error/log text."""
    return _ANSI_RE.sub("", text or "")


def format_bytes(n) -> str:
    if not n or n <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    i = min(int(math.floor(math.log(n, 1024))), len(units) - 1)
    v = n / (1024 ** i)
    return f"{v:.1f} {units[i]}"


def format_speed(bps) -> str:
    return f"{format_bytes(bps)}/s" if bps else "--"


def format_eta(seconds) -> str:
    if seconds is None or seconds < 0:
        return "--"
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}m {s}s"
    h, m = divmod(m, 60)
    return f"{h}h {m}m"


def looks_like_url(s: str) -> bool:
    s = (s or "").strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(("http://", "https://", "file://", "ftp://")):
        return True
    return bool(re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", s, re.I))


def normalize_url(s: str) -> str:
    s = (s or "").strip()
    if s and not s.lower().startswith(("http://", "https://", "file://", "ftp://")):
        s = "https://" + s
    return s


def is_playlist_info(info: Dict[str, Any]) -> bool:
    return isinstance(info, dict) and "entries" in info


def sanitize_proxy_string(protocol, host, port, user=None, password=None) -> Optional[str]:
    host = (host or "").strip()
    port = str(port or "").strip()
    if not host:
        return None
    if "://" in host:  # user pasted a full proxy URL
        return host
    if not port.isdigit():
        return None
    auth = f"{user}:{password or ''}@" if user else ""
    return f"{protocol}://{auth}{host}:{port}"


def get_proxy_from_browser() -> Optional[str]:
    """Read the system proxy (Windows registry, then env vars) and normalize the scheme."""
    if sys.platform.startswith("win"):
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER),
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            )
            if winreg.QueryValueEx(key, "ProxyEnable")[0]:
                raw = str(winreg.QueryValueEx(key, "ProxyServer")[0])
                if "=" in raw or ";" in raw:  # "http=host:port;https=host:port" form
                    parts = dict(p.split("=", 1) for p in raw.split(";") if "=" in p)
                    raw = parts.get("https") or parts.get("http") or ""
                if raw and "://" not in raw:
                    raw = "http://" + raw
                return raw or None
        except Exception:
            pass
    for var in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        v = os.environ.get(var)
        if v:
            return v if "://" in v else "http://" + v
    return None


_INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WIN_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *{f"COM{i}" for i in range(1, 10)},
    *{f"LPT{i}" for i in range(1, 10)},
}


def sanitize_filename(name: str, fallback: str = "download") -> str:
    """Strip path traversal and Windows-illegal characters from a filename."""
    raw = unquote((name or "").strip())
    raw = os.path.basename(raw.replace("\\", "/"))
    cleaned = _INVALID_WIN_CHARS.sub("_", raw).strip(" .")
    if not cleaned:
        cleaned = fallback
    stem, ext = os.path.splitext(cleaned)
    if stem.upper() in _RESERVED_WIN_NAMES:
        stem = "_" + stem
    if len(stem) > 180:
        stem = stem[:180].rstrip(" .")
    return f"{stem}{ext}" if stem else fallback


def parse_content_disposition(header_val: str) -> Optional[str]:
    """Extract filename from Content-Disposition (supports RFC 5987 filename* and quoted filename)."""
    if not header_val:
        return None
    # Prefer RFC 5987 extended filename*=charset'lang'value
    m_ext = re.search(r"filename\*\s*=\s*([^;]+)", header_val, re.I)
    if m_ext:
        val = m_ext.group(1).strip().strip('"').strip("'")
        parts = val.split("'", 2)
        if len(parts) == 3:
            charset = parts[0] or "utf-8"
            try:
                return unquote(parts[2], encoding=charset, errors="replace")
            except LookupError:
                return unquote(parts[2])
        return unquote(val)
    m_std = re.search(r'filename\s*=\s*"([^"]+)"', header_val, re.I)
    if m_std:
        return unquote(m_std.group(1))
    m_bare = re.search(r"filename\s*=\s*([^;]+)", header_val, re.I)
    if m_bare:
        return unquote(m_bare.group(1).strip().strip('"').strip("'"))
    return None


def unique_filepath(directory: str, filename: str) -> str:
    """Return a non-colliding path inside directory, appending ' (1)', ' (2)', ... if needed."""
    filename = sanitize_filename(filename)
    base, ext = os.path.splitext(filename)
    cand = os.path.join(directory, filename)
    n = 1
    while os.path.exists(cand):
        cand = os.path.join(directory, f"{base} ({n}){ext}")
        n += 1
    return cand


def reveal_in_explorer(path: str) -> bool:
    """Open Windows Explorer and highlight `path` if it exists."""
    import subprocess
    if not path or not os.path.exists(path):
        return False
    if sys.platform == "win32":
        try:
            norm = os.path.normpath(path)
            if os.path.isdir(norm):
                subprocess.Popen(["explorer.exe", norm])
            else:
                subprocess.Popen(["explorer.exe", f"/select,{norm}"])
            return True
        except Exception:
            return False
    return False
