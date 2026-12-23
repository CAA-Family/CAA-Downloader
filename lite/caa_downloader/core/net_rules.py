# -*- coding: utf-8 -*-
"""Which proxy a host uses: the "no proxy" list, automatic configuration scripts (PAC) and reachability checks."""

import ipaddress
import re
import socket
import sys
import threading
import time
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from caa_downloader.storage.logger import get_logger

log = get_logger("core.net_rules")


def parse_host_list(raw) -> List[str]:
    """Split user text (lines, commas, spaces) or a list into clean entries."""
    text = raw if isinstance(raw, str) else "\n".join(str(x) for x in (raw or []))
    return list(dict.fromkeys(p.strip() for p in re.split(r"[\s,;]+", text) if p.strip()))


def host_of(url: str) -> str:
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def host_matches(host: str, pattern: str) -> bool:
    """`example.com` and `*.example.com` match the domain and its subdomains; also `*`, `10.0.*`, IPs and CIDR ranges."""
    host = (host or "").strip().strip("[]").lower().rstrip(".")
    pat = re.sub(r"^[a-z][a-z0-9+.-]*://", "", (pattern or "").strip().lower())
    if not host or not pat:
        return False
    if pat == "*":
        return True
    if pat == "<local>":
        return "." not in host and ":" not in host
    try:
        return ipaddress.ip_address(host) in ipaddress.ip_network(pat, strict=False)
    except ValueError:
        pass
    pat = pat.split("/", 1)[0]
    pat = re.sub(r":\d+$", "", pat)
    pat = pat[2:] if pat.startswith("*.") else pat.lstrip(".")
    if "*" in pat:
        return re.fullmatch(".*".join(re.escape(p) for p in pat.split("*")), host) is not None
    return bool(pat) and (host == pat or host.endswith("." + pat))


def host_in_list(url: str, patterns: Iterable[str]) -> bool:
    host = host_of(url)
    return bool(host) and any(host_matches(host, p) for p in patterns or ())


# ---------- PAC (automatic proxy configuration) ----------

_PAC_CACHE: Dict[Tuple[str, str], Tuple[float, Optional[str]]] = {}
_PAC_RUNNING = set()
_PAC_LOCK = threading.Lock()
_PAC_TTL = 300.0


def pac_supported() -> bool:
    return sys.platform == "win32"


def parse_pac_result(text: str) -> str:
    """First usable entry of `PROXY a:1; SOCKS b:2; DIRECT` or of WinHTTP's `a:1;b:2` as a proxy URL ("" = direct)."""
    for part in re.split(r"[;\s]*;[;\s]*", str(text or "").strip()):
        m = re.fullmatch(r"(?:(proxy|https?|socks[45]?)[ =:/]+)?([^\s=/]+:\d+)", part.strip(), re.I)
        if m:
            kind = (m.group(1) or "").lower()
            return ("socks5" if kind.startswith("socks") else "http") + "://" + m.group(2)
        if part.strip().lower() == "direct":
            return ""
    return ""


def _winhttp_proxy_for_url(url: str, pac_url: str) -> Optional[str]:
    import ctypes
    from ctypes import wintypes

    class AutoProxyOptions(ctypes.Structure):
        _fields_ = [("dwFlags", wintypes.DWORD), ("dwAutoDetectFlags", wintypes.DWORD),
                    ("lpszAutoConfigUrl", wintypes.LPCWSTR), ("lpvReserved", wintypes.LPVOID),
                    ("dwReserved", wintypes.DWORD), ("fAutoLogonIfChallenged", wintypes.BOOL)]

    class ProxyInfo(ctypes.Structure):
        _fields_ = [("dwAccessType", wintypes.DWORD), ("lpszProxy", wintypes.LPVOID), ("lpszProxyBypass", wintypes.LPVOID)]

    lib = ctypes.WinDLL("winhttp", use_last_error=True)
    lib.WinHttpOpen.restype = wintypes.LPVOID
    lib.WinHttpOpen.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    lib.WinHttpGetProxyForUrl.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR, ctypes.POINTER(AutoProxyOptions),
                                          ctypes.POINTER(ProxyInfo)]
    lib.WinHttpSetTimeouts.argtypes = [wintypes.LPVOID] + [ctypes.c_int] * 4
    lib.WinHttpCloseHandle.argtypes = [wintypes.LPVOID]
    free = ctypes.WinDLL("kernel32").GlobalFree
    free.argtypes = [wintypes.LPVOID]

    session = lib.WinHttpOpen("CAA Downloader", 1, None, None, 0)  # 1 = no proxy for fetching the script itself
    if not session:
        return None
    try:
        lib.WinHttpSetTimeouts(session, 5000, 10000, 10000, 15000)
        # 2 = use the given script address, 0x10000 = run in this process: the Windows service can take half a minute
        opts = AutoProxyOptions(2 | 0x10000, 0, pac_url, None, 0, True)
        info = ProxyInfo()
        if not lib.WinHttpGetProxyForUrl(session, url, ctypes.byref(opts), ctypes.byref(info)):
            log.warning("The proxy script could not be used (error %s)", ctypes.get_last_error())
            return None
        try:
            return parse_pac_result(ctypes.wstring_at(info.lpszProxy)) if info.lpszProxy else ""
        finally:
            for ptr in (info.lpszProxy, info.lpszProxyBypass):
                if ptr:
                    free(ptr)
    finally:
        lib.WinHttpCloseHandle(session)


def pac_lookup(url: str, pac_url: str) -> Tuple[bool, Optional[str]]:
    """
    (finished, result) without waiting. Windows can need many seconds for the first answer, so the script runs
    in the background; the result is a proxy URL, "" for a direct connection or None when the script failed.
    """
    if not pac_supported() or not pac_url:
        return True, None
    key = (pac_url, host_of(url))
    with _PAC_LOCK:
        hit = _PAC_CACHE.get(key)
        # A failure is remembered only briefly, so that a fixed script or network is noticed soon
        if hit and time.monotonic() - hit[0] < (_PAC_TTL if hit[1] is not None else 20.0):
            return True, hit[1]
        if key in _PAC_RUNNING:
            return False, None
        _PAC_RUNNING.add(key)
    sp = urlsplit(url)
    # The script sees only scheme and host: paths and queries of downloads can hold secrets
    safe_url = f"{sp.scheme}://{sp.netloc.rsplit('@', 1)[-1]}/"

    def run():
        res = None
        try:
            res = _winhttp_proxy_for_url(safe_url, pac_url)
        except Exception as e:
            log.warning("The proxy script failed: %s", e)
        with _PAC_LOCK:
            _PAC_CACHE[key] = (time.monotonic(), res)
            _PAC_RUNNING.discard(key)

    threading.Thread(target=run, daemon=True, name="CAA-PAC").start()
    return False, None


def pac_proxy_for(url: str, pac_url: str, *, timeout: float = 1.5) -> Optional[str]:
    """Like `pac_lookup`, but waits a moment for the answer."""
    end = time.monotonic() + timeout
    while True:
        done, res = pac_lookup(url, pac_url)
        if done or time.monotonic() > end:
            return res
        time.sleep(0.02)


def proxy_decision_pending(settings, url: str) -> bool:
    """True while the proxy script is still being asked about this host; downloads wait for the answer."""
    return (settings.proxy_mode == "pac" and not host_in_list(url, settings.no_proxy_hosts)
            and not pac_lookup(url, settings.proxy_pac_url)[0])


def proxy_rule_for_url(settings, url: str) -> Optional[Tuple[Optional[str], bool]]:
    """(proxy, trust_env) when the "no proxy" list or the proxy script decides about this address, else None."""
    if not url or settings.proxy_mode == "none":
        return None
    if host_in_list(url, settings.no_proxy_hosts):
        return "", False
    if settings.proxy_mode == "pac":
        chosen = pac_proxy_for(url, settings.proxy_pac_url)
        return (None, True) if chosen is None else (chosen, False)
    return None


# ---------- Reachability ----------

def is_loopback_host(host: str) -> bool:
    host = (host or "").strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def os_reports_offline() -> bool:
    """True only when Windows itself says that no network is connected."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        flags = ctypes.c_ulong(0)
        return not ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0)
    except Exception:
        return False


def can_reach(host: str, port: int, timeout: float = 4.0) -> bool:
    """True when the machine answers at all; a refused connection also proves that the network works."""
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except ConnectionRefusedError:
        return True
    except OSError:
        return False
