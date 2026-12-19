# -*- coding: utf-8 -*-
"""
Lightweight stdlib-only secret protection using Windows DPAPI (`CryptProtectData` / `CryptUnprotectData`).

Design guarantees:
- Pure Python stdlib (`ctypes`, `base64`, `json`) with zero Qt or third-party imports so it can be
  used identically by `ConfigManager`, `StateDatabase`, and the lightweight `caa_native_host.exe`.
- On Windows, protects secrets with the current Windows user's DPAPI key (`CRYPTPROTECT_UI_FORBIDDEN`).
- Automatically and safely migrates legacy plaintext values (returns unprefixed strings untouched on read).
- Graceful non-Windows fallback (`enc:b64:`) so tests and cross-platform environments round-trip cleanly.
"""

import base64
import ctypes
import json
import sys
from typing import Any, Dict

DPAPI_PREFIX = "enc:dpapi:"
B64_PREFIX = "enc:b64:"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1

SENSITIVE_HEADER_KEYS = frozenset({
    "cookie",
    "set-cookie",
    "authorization",
    "proxy-authorization",
    "x-auth-token",
    "x-api-key",
    "x-csrf-token",
    "x-session-token",
    "x-access-token",
    "_caa_token",
    "_caa_cookie",
})


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _dpapi_protect_bytes(plaintext: bytes, description: str = "CAA Downloader Secret") -> bytes:
    if sys.platform != "win32" or not plaintext:
        return plaintext
    buf = (ctypes.c_ubyte * len(plaintext)).from_buffer_copy(plaintext)
    blob_in = _DATA_BLOB(len(plaintext), buf)
    blob_out = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in),
        description,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError(f"CryptProtectData failed (err={ctypes.GetLastError()})")
    try:
        return bytes(ctypes.string_at(blob_out.pbData, blob_out.cbData))
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect_bytes(ciphertext: bytes) -> bytes:
    if sys.platform != "win32" or not ciphertext:
        return ciphertext
    buf = (ctypes.c_ubyte * len(ciphertext)).from_buffer_copy(ciphertext)
    blob_in = _DATA_BLOB(len(ciphertext), buf)
    blob_out = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError(f"CryptUnprotectData failed (err={ctypes.GetLastError()})")
    try:
        return bytes(ctypes.string_at(blob_out.pbData, blob_out.cbData))
    finally:
        kernel32.LocalFree(blob_out.pbData)


def is_protected_secret(value: Any) -> bool:
    """Return True if `value` already carries an encrypted vault prefix."""
    return isinstance(value, str) and (value.startswith(DPAPI_PREFIX) or value.startswith(B64_PREFIX))


def protect_secret(value: str) -> str:
    """Encrypt a plaintext string for storage on disk (idempotent if already protected)."""
    if not value or not isinstance(value, str):
        return ""
    if is_protected_secret(value):
        return value
    raw = value.encode("utf-8")
    if sys.platform == "win32":
        try:
            enc = _dpapi_protect_bytes(raw)
            return DPAPI_PREFIX + base64.b64encode(enc).decode("ascii")
        except Exception:
            # Safe fallback if DPAPI is unavailable in a restricted service session
            return B64_PREFIX + base64.b64encode(raw).decode("ascii")
    return B64_PREFIX + base64.b64encode(raw).decode("ascii")


def unprotect_secret(value: str) -> str:
    """Decrypt a protected secret back to plaintext; passes legacy plaintext strings through safely."""
    if not value or not isinstance(value, str):
        return ""
    if value.startswith(DPAPI_PREFIX):
        b64 = value[len(DPAPI_PREFIX):]
        if not b64:
            return ""
        try:
            raw = base64.b64decode(b64.encode("ascii"))
            if sys.platform == "win32":
                return _dpapi_unprotect_bytes(raw).decode("utf-8", errors="replace")
            return ""
        except Exception:
            return ""
    if value.startswith(B64_PREFIX):
        b64 = value[len(B64_PREFIX):]
        if not b64:
            return ""
        try:
            return base64.b64decode(b64.encode("ascii")).decode("utf-8", errors="replace")
        except Exception:
            return ""
    return value


def is_sensitive_header_key(key: str) -> bool:
    """Return True when an HTTP header or metadata key holds credentials/cookies/tokens."""
    low = (key or "").strip().lower()
    if not low:
        return False
    if low in SENSITIVE_HEADER_KEYS:
        return True
    if low.startswith("_caa_"):
        return low.endswith(("_token", "_cookie", "_secret", "_password"))
    return low.endswith(("-token", "_token", "-secret", "_secret", "-key", "password"))


def protect_headers_json(raw_json: str) -> str:
    """Encrypt sensitive string values (Cookie, Authorization, tokens, etc.) inside a JSON headers dict."""
    if not raw_json or not isinstance(raw_json, str):
        return raw_json or ""
    try:
        parsed = json.loads(raw_json)
    except Exception:
        return raw_json
    if not isinstance(parsed, dict) or not parsed:
        return raw_json
    changed = False
    out: Dict[str, Any] = {}
    for k, v in parsed.items():
        if isinstance(k, str) and isinstance(v, str) and v and is_sensitive_header_key(k):
            prot = protect_secret(v)
            if prot != v:
                changed = True
            out[k] = prot
        else:
            out[k] = v
    if not changed:
        return raw_json
    return json.dumps(out, ensure_ascii=False)


def unprotect_headers_json(raw_json: str) -> str:
    """Decrypt any protected values inside a stored JSON headers dict back to plaintext."""
    if not raw_json or not isinstance(raw_json, str):
        return raw_json or ""
    if DPAPI_PREFIX not in raw_json and B64_PREFIX not in raw_json:
        return raw_json
    try:
        parsed = json.loads(raw_json)
    except Exception:
        return raw_json
    if not isinstance(parsed, dict) or not parsed:
        return raw_json
    changed = False
    out: Dict[str, Any] = {}
    for k, v in parsed.items():
        if isinstance(v, str) and is_protected_secret(v):
            out[k] = unprotect_secret(v)
            changed = True
        else:
            out[k] = v
    if not changed:
        return raw_json
    return json.dumps(out, ensure_ascii=False)
