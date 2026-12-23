# -*- coding: utf-8 -*-
"""General-purpose formatting, URL, filename, and proxy utilities."""

import math
import os
import re
import sys
from typing import Any, Dict, Iterable, Optional
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    """Remove terminal ANSI color/CSI escape sequences from error/log text."""
    return _ANSI_RE.sub("", text or "")


def format_bytes(n) -> str:
    if n is None:
        return "0 B"
    try:
        val = float(n)
    except (TypeError, ValueError):
        return "0 B"
    if not math.isfinite(val) or val <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    i = max(0, min(int(math.floor(math.log(val, 1024))), len(units) - 1))
    v = val / (1024 ** i)
    return f"{v:.1f} {units[i]}"


def format_speed(bps) -> str:
    if bps is None:
        return "--"
    try:
        val = float(bps)
    except (TypeError, ValueError):
        return "--"
    if not math.isfinite(val) or val <= 0:
        return "--"
    return f"{format_bytes(val)}/s"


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
    port_num = int(port)
    if port_num < 1 or port_num > 65535:
        return None
    if user:
        enc_u = quote(str(user), safe="")
        enc_p = quote(str(password or ""), safe="")
        auth = f"{enc_u}:{enc_p}@"
    else:
        auth = ""
    return f"{protocol}://{auth}{host}:{port_num}"


def get_proxy_from_browser() -> Optional[str]:
    """Read the system proxy (Windows registry, then env vars) and normalize the scheme."""
    if sys.platform.startswith("win"):
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            ) as key:
                enabled = winreg.QueryValueEx(key, "ProxyEnable")[0]
                if enabled:
                    raw = str(winreg.QueryValueEx(key, "ProxyServer")[0] or "").strip()
                    scheme_hint = "http"
                    if "=" in raw or ";" in raw:  # "http=host:port;https=host:port;socks=host:port"
                        parts = {}
                        for entry in raw.split(";"):
                            if "=" in entry:
                                k, v = entry.split("=", 1)
                                parts[k.strip().lower()] = v.strip()
                        if parts.get("https"):
                            raw = parts["https"]
                        elif parts.get("http"):
                            raw = parts["http"]
                        elif parts.get("socks"):
                            raw = parts["socks"]
                            scheme_hint = "socks5"
                        else:
                            raw = ""
                    if raw and "://" not in raw:
                        raw = f"{scheme_hint}://{raw}"
                    return raw or None
        except Exception:
            pass
    for var in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        v = (os.environ.get(var) or "").strip()
        if v:
            return v if "://" in v else "http://" + v
    return None


_SENSITIVE_QUERY_KEYS = frozenset({
    "x", "token", "access_token", "auth", "sig", "signature", "key", "secret",
    "password", "pass", "pwd", "jwt", "session", "sid", "cookie",
    "x-amz-signature", "x-amz-security-token", "x-amz-credential", "x-goog-signature", "x-goog-credential",
    "hdnts", "hdnea", "policy",
})


def redact_url_secrets(url: str) -> str:
    """Mask embedded credentials and sensitive query tokens before writing URLs to logs."""
    raw = str(url or "")
    if not raw or "://" not in raw:
        return raw
    try:
        sp = urlsplit(raw)
        netloc = sp.netloc
        if "@" in netloc:
            netloc = "***@" + netloc.rsplit("@", 1)[-1]
        query = sp.query
        if query:
            pairs = parse_qsl(query, keep_blank_values=True)
            redacted = []
            changed = False
            for k, v in pairs:
                if k.lower() in _SENSITIVE_QUERY_KEYS and v:
                    redacted.append((k, "***"))
                    changed = True
                else:
                    redacted.append((k, v))
            if changed:
                query = urlencode(redacted)
        return urlunsplit((sp.scheme, netloc, sp.path, query, sp.fragment))
    except Exception:
        return raw.split("?", 1)[0]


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
    first_seg = stem.split(".", 1)[0].upper()
    if first_seg in _RESERVED_WIN_NAMES:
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


def fit_filename(filename: str, *directories: str) -> str:
    """Shorten the name so that the file, its .part file and a " (n)" fit the limits of the system in these folders."""
    stem, ext = os.path.splitext(filename)
    if len(ext) > 24:
        stem, ext = filename, ""
    spare = 14  # " (999)" + ".part" and a little more
    if sys.platform == "win32":
        longest = max((len(os.path.abspath(d)) for d in directories if d), default=0)
        room = max(12, 258 - longest - len(ext) - spare)
        stem = stem[:room]
    else:
        room = max(12, 255 - len(ext.encode("utf-8")) - spare)
        stem = stem.encode("utf-8")[:room].decode("utf-8", "ignore")
    return (stem.rstrip(" .") or "download") + ext


def unique_filepath(directory: str, filename: str, extra_dirs: Optional[Iterable[str]] = None) -> str:
    """Return a non-colliding path inside directory (also checking .part files), appending ' (1)', ' (2)', ..."""
    filename = fit_filename(sanitize_filename(filename), directory, *(extra_dirs or ()))
    base, ext = os.path.splitext(filename)
    check_dirs = [d for d in (extra_dirs or ()) if d]

    def _taken(path: str) -> bool:
        if os.path.exists(path) or os.path.exists(path + ".part"):
            return True
        bname = os.path.basename(path)
        for ed in check_dirs:
            if os.path.exists(os.path.join(ed, bname + ".part")):
                return True
        return False

    cand = os.path.join(directory, filename)
    n = 1
    while _taken(cand):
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
