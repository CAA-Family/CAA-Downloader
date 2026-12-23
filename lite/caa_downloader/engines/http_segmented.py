# -*- coding: utf-8 -*-
"""
Multi-connection HTTP/HTTPS download engine (httpx[socks] + asyncio) with:
- Real Dynamic Segmentation (IDM-style work-stealing on largest remaining segment)
- Smart Resume with ETag / Last-Modified / If-Range validation + SQLite WAL segment persistence
- Buffered random-access disk writes (256 KB batches, crash-safe offset tracking)
- Single-stream fallback when Range is unsupported or Content-Length is unknown
- Live Global + Per-Task Token-Bucket speed throttling without dropping connections
- Disk space pre-check, conflict policy (rename/overwrite/skip), 429 Retry-After, custom headers
- Reusable synchronous HEAD/Range probe helper for interactive Add URL dialog & Refresh URL
"""

import asyncio
import concurrent.futures
import datetime
import email.utils
import errno
import json
import mimetypes
import os
import random
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from caa_downloader.constants import DEFAULT_USER_AGENT
from caa_downloader.core.models import SegmentState
from caa_downloader.core.rate_limiter import CompositeRateLimiter, HostConnectionLimiter
from caa_downloader.core.url_router import classify_file_category, decide_engine, url_filename
from caa_downloader.engines.base import BaseDownloadWorker
from caa_downloader.storage.logger import get_logger
from caa_downloader.utils import (
    parse_content_disposition,
    redact_url_secrets,
    sanitize_filename,
    fit_filename,
    unique_filepath,
)

log = get_logger("engines.http_segmented")

FTP_UNSUPPORTED_ERROR = "FTP links are not supported yet. Please use an HTTP or HTTPS link."
_HTTP2_AVAILABLE: Optional[bool] = None
_PATH_RESERVE_LOCK = threading.Lock()


def _is_loopback_url(url: str) -> bool:
    try:
        host = (urlparse((url or "").strip()).hostname or "").lower()
        return host in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


def is_http2_available() -> bool:
    """Return True if optional `h2` package is importable for httpx HTTP/2 multiplexing."""
    global _HTTP2_AVAILABLE
    if _HTTP2_AVAILABLE is None:
        try:
            import h2  # noqa: F401
            _HTTP2_AVAILABLE = True
        except ImportError:
            _HTTP2_AVAILABLE = False
    return bool(_HTTP2_AVAILABLE)


def is_unsupported_ftp_url(url: str) -> bool:
    """Return True for `ftp://`, `ftps://`, or `sftp://` URLs not supported by httpx."""
    try:
        scheme = (urlparse((url or "").strip()).scheme or "").lower()
        return scheme in ("ftp", "ftps", "sftp")
    except Exception:
        return False


def parse_retry_after(
    header_val: str,
    *,
    now: Optional[datetime.datetime] = None,
    max_wait: float = 30.0,
    min_wait: float = 0.3,
) -> Optional[float]:
    """Parse RFC 9110 `Retry-After` (delta seconds or HTTP-date) into clamped wait seconds."""
    raw = (header_val or "").strip()
    if not raw:
        return None
    try:
        secs = float(raw)
        return min(max_wait, max(min_wait, secs))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        ref = now or datetime.datetime.now(datetime.timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=datetime.timezone.utc)
        delta = (dt - ref).total_seconds()
        return min(max_wait, max(min_wait, delta))
    except Exception:
        return None


def compute_backoff_delay(
    attempt: int,
    *,
    base: float = 0.6,
    cap: float = 30.0,
    jitter_ratio: float = 0.25,
    retry_after: str = "",
    now: Optional[datetime.datetime] = None,
) -> float:
    """Exponential backoff with jitter, honoring server `Retry-After` headers when present."""
    ra = parse_retry_after(retry_after, now=now, max_wait=cap)
    if ra is not None:
        return ra
    exp = min(cap, base * (2.0 ** max(0, int(attempt) - 1)))
    if jitter_ratio > 0:
        spread = exp * jitter_ratio
        exp = max(0.1, exp + random.uniform(-spread, spread))
    return min(cap, exp)


@dataclass
class ProbeResult:
    ok: bool
    url: str
    final_url: str = ""
    filename: str = ""
    total: int = 0
    mime_type: str = ""
    accept_ranges: bool = False
    etag: str = ""
    last_modified: str = ""
    content_disposition: str = ""
    category: str = "other"
    status_code: int = 0
    error: str = ""
    is_media_page: bool = False
    digest: str = ""


def _extract_http_digest(headers) -> str:
    return ""
    try:
        from caa_downloader.tools.hasher import parse_http_digest_header
        return parse_http_digest_header(d_hdr, rd_hdr)
    except Exception:
        return ""


def resolve_http_filename(url: str, final_url: str, content_disp: str, mime: str) -> str:
    name = parse_content_disposition(content_disp)
    if not name:
        name = url_filename(final_url) or url_filename(url)
    name = sanitize_filename(name, fallback="download")
    stem, ext = os.path.splitext(name)
    if not ext and mime:
        clean_mime = mime.split(";", 1)[0].strip().lower()
        guessed = mimetypes.guess_extension(clean_mime) or ""
        if guessed and guessed not in (".jpe", ".ksh", ".bat"):
            name = stem + guessed
    return name


def _parse_total_from_content_range(cr: str) -> int:
    if "/" in cr:
        tail = cr.rsplit("/", 1)[-1].strip()
        if tail.isdigit():
            return int(tail)
    return 0


def probe_url_head(
    url: str,
    *,
    proxy: Optional[str] = None,
    trust_env: bool = True,
    user_agent: str = "",
    custom_headers: Optional[Dict[str, str]] = None,
    timeout: float = 12.0,
) -> ProbeResult:
    """
    Lightweight synchronous probe (HEAD with Range: bytes=0-0 fallback) used by the
    interactive Add URL dialog and Refresh Download Address validation.
    """
    if is_unsupported_ftp_url(url):
        return ProbeResult(ok=False, url=url, error=FTP_UNSUPPORTED_ERROR)

    headers = {
        "User-Agent": (user_agent or "").strip() or DEFAULT_USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
    }
    if custom_headers:
        for k, v in custom_headers.items():
            if k and v is not None:
                headers[str(k)] = str(v)

    use_h2 = is_http2_available()
    eff_trust_env = False if (not proxy and _is_loopback_url(url)) else trust_env
    client_kw: Dict[str, Any] = {
        "follow_redirects": True,
        "trust_env": eff_trust_env,
        "http2": use_h2,
        "timeout": httpx.Timeout(connect=timeout, read=timeout, write=timeout, pool=timeout),
        "headers": headers,
    }
    if proxy:
        client_kw["proxy"] = proxy

    for _proto_try in range(2 if use_h2 else 1):
        try:
            try:
                client_ctx = httpx.Client(**client_kw)
            except ImportError:
                client_kw["http2"] = False
                use_h2 = False
                client_ctx = httpx.Client(**client_kw)
            with client_ctx as client:
                resp = client.head(url)
                status = resp.status_code
                final_url = str(resp.url)
                mime = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                cd = resp.headers.get("content-disposition") or ""
                cl_raw = resp.headers.get("content-length", "")
                total = int(cl_raw) if cl_raw.isdigit() else 0
                accept_ranges = "bytes" in (resp.headers.get("accept-ranges") or "").lower()
                etag = (resp.headers.get("etag") or "").strip()
                last_mod = (resp.headers.get("last-modified") or "").strip()
                digest = _extract_http_digest(resp.headers)

                # Fall back to a 1-byte Range GET if HEAD is rejected or incomplete
                if status in (403, 405, 501) or (status < 400 and (total == 0 or not accept_ranges)):
                    try:
                        with client.stream("GET", url, headers={"Range": "bytes=0-0"}) as g:
                            g_status = g.status_code
                            if g_status in (200, 206):
                                status = g_status
                                final_url = str(g.url)
                                mime = (g.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                                cd = g.headers.get("content-disposition") or cd
                                etag = (g.headers.get("etag") or etag).strip()
                                last_mod = (g.headers.get("last-modified") or last_mod).strip()
                                digest = _extract_http_digest(g.headers) or digest
                                if g_status == 206:
                                    accept_ranges = True
                                    cr_tot = _parse_total_from_content_range(g.headers.get("content-range", ""))
                                    if cr_tot > 0:
                                        total = cr_tot
                                else:
                                    g_cl = g.headers.get("content-length", "")
                                    if g_cl.isdigit():
                                        total = int(g_cl)
                                    if "bytes" in (g.headers.get("accept-ranges") or "").lower():
                                        accept_ranges = True
                    except Exception:
                        pass

                if status >= 400:
                    return ProbeResult(
                        ok=False, url=url, final_url=final_url, status_code=status,
                        error=f"HTTP {status} {resp.reason_phrase or ''}".strip(),
                    )

                is_media = decide_engine(final_url, mime, cd) == "media"
                fname = resolve_http_filename(url, final_url, cd, mime)
                cat = classify_file_category(title=fname, url=final_url, mime=mime, engine="media" if is_media else "direct")
                return ProbeResult(
                    ok=True,
                    url=url,
                    final_url=final_url,
                    filename=fname,
                    total=total,
                    mime_type=mime,
                    accept_ranges=accept_ranges,
                    etag=etag,
                    last_modified=last_mod,
                    content_disposition=cd,
                    category=cat,
                    status_code=status,
                    is_media_page=is_media,
                    digest=digest,
                )
        except httpx.ProtocolError:
            if client_kw.get("http2"):
                client_kw["http2"] = False
                continue
            return ProbeResult(ok=False, url=url, error="ProtocolError during probe")
        except Exception as e:
            return ProbeResult(ok=False, url=url, error=f"{type(e).__name__}: {e}"[:260])
    return ProbeResult(ok=False, url=url, error="Probe failed")


class _FallbackToSingle(Exception):
    """Internal signal when a server stops honoring Range requests mid-transfer."""


class _HardHttpError(Exception):
    """Non-retryable HTTP error (e.g., 401/403/404)."""


class _UserError(Exception):
    """Clean user-facing error message emitted without Python exception class prefix."""


def _is_strong_etag(etag: str) -> bool:
    """RFC 9110 §13.1.5: If-Range requires a strong validator (Weak ETags `W/...` are invalid)."""
    e = (etag or "").strip()
    return bool(e) and not e.lower().startswith("w/")


def _remote_file_changed(status: int, headers, total: int, etag: str, last_mod: str) -> bool:
    """
    True when a response explicitly contradicts the size / ETag / Last-Modified of the bytes already on disk.
    Missing validators are treated as "unknown" (not changed), because many servers omit them.
    """
    r_total = _parse_total_from_content_range(headers.get("content-range") or "")
    if status == 200:
        cl = headers.get("content-length") or ""
        r_total = int(cl) if cl.isdigit() else 0
    if total > 0 and r_total > 0 and r_total != total:
        return True
    r_etag = (headers.get("etag") or "").strip()
    if etag and r_etag:
        return re.sub(r"^[Ww]/", "", etag) != re.sub(r"^[Ww]/", "", r_etag)
    r_last_mod = (headers.get("last-modified") or "").strip()
    return bool(last_mod and r_last_mod and r_last_mod != last_mod)


def _may_forward_credentials(url: str, final_url: str) -> bool:
    """Same rule httpx applies to redirects: same origin, or a plain http -> https upgrade of the same host."""
    ports = {"http": 80, "https": 443}
    a, b = httpx.URL(url), httpx.URL(final_url)
    a_port, b_port = a.port or ports.get(a.scheme), b.port or ports.get(b.scheme)
    if a.host != b.host:
        return False
    return (a.scheme, a_port) == (b.scheme, b_port) or (a.scheme, a_port, b.scheme, b_port) == ("http", 80, "https", 443)


def _try_mark_windows_sparse(file_obj) -> bool:
    """
    Mark a newly created Windows NTFS file as sparse (`FSCTL_SET_SPARSE`) before `truncate(total)`.
    Prevents Windows NTFS Valid Data Length (VDL) synchronous multi-GB zero-fill stalls when
    high-offset segments flush before earlier segments finish. Safe no-op on non-NTFS/non-Windows.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        import msvcrt

        FSCTL_SET_SPARSE = 0x000900C4
        handle = msvcrt.get_osfhandle(file_obj.fileno())
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        dev_io = k32.DeviceIoControl
        dev_io.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPVOID,
        ]
        dev_io.restype = wintypes.BOOL
        bytes_ret = wintypes.DWORD(0)
        return bool(
            dev_io(wintypes.HANDLE(handle), FSCTL_SET_SPARSE, None, 0, None, 0, ctypes.byref(bytes_ret), None)
        )
    except Exception:
        return False


def _is_windows_sparse_file(path: str) -> bool:
    if sys.platform != "win32" or not path or not os.path.isfile(path):
        return False
    try:
        import ctypes
        from ctypes import wintypes

        FILE_ATTRIBUTE_SPARSE_FILE = 0x00000200
        INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_attr = k32.GetFileAttributesW
        get_attr.argtypes = [wintypes.LPCWSTR]
        get_attr.restype = wintypes.DWORD
        attrs = int(get_attr(os.path.abspath(path)))
        return attrs != INVALID_FILE_ATTRIBUTES and bool(attrs & FILE_ATTRIBUTE_SPARSE_FILE)
    except Exception:
        return False


class HttpSegmentedWorker(BaseDownloadWorker):
    """
    IDM-grade multi-connection HTTP/HTTPS download worker powered by httpx[socks] + asyncio.
    """

    CHUNK_SIZE = 64 * 1024                # 64 KB stream read chunks (smooth progress, Snail Mode & Pause)
    WRITE_BUFFER_SIZE = 1024 * 1024       # 1 MB buffered disk flush per segment
    MIN_SEGMENT_TOTAL = 256 * 1024        # files >= 256 KB use multi-connection segmentation
    MIN_SPLIT_REMAINING = 128 * 1024      # dynamic work-stealing threshold
    SEGMENT_MAX_RETRIES = 6
    SINGLE_MAX_RETRIES = 4
    STOP_GRACE = 1.0                      # seconds a paused / canceled run may take before it is cut off
    SEGMENT_SAVE_INTERVAL = 1.5           # seconds between periodic segment DB flushes

    def __init__(
        self,
        task_id: str,
        url: str,
        download_dir: str,
        pause_event: threading.Event,
        cancel_event: threading.Event,
        *,
        proxy: Optional[str] = None,
        trust_env: bool = True,
        user_agent: str = "",
        custom_headers: Optional[Dict[str, str]] = None,
        max_connections: int = 8,
        per_host_limit: int = 8,
        temp_dir: str = "",
        conflict_policy: str = "rename",
        existing_temp_file: str = "",
        existing_segments: Optional[List[Dict[str, Any]]] = None,
        expected_etag: str = "",
        expected_last_modified: str = "",
        expected_total: int = 0,
        preferred_filename: str = "",
        rate_limiter: Optional[CompositeRateLimiter] = None,
        host_limiter: Optional[HostConnectionLimiter] = None,
        allow_media_fallback: bool = False,
        on_segments_persist: Optional[Callable[[str, List[Dict[str, Any]]], None]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.task_id = task_id
        self.url = url
        self.download_dir = download_dir
        self.pause_event = pause_event
        self.cancel_event = cancel_event
        self.proxy = proxy
        self.trust_env = trust_env
        self.user_agent = (user_agent or "").strip() or DEFAULT_USER_AGENT
        self.custom_headers = dict(custom_headers or {})
        self.max_connections = max(1, min(32, int(max_connections or 8)))
        self.per_host_limit = max(1, min(32, int(per_host_limit or 8)))
        self.temp_dir = (temp_dir or "").strip()
        self.conflict_policy = conflict_policy if conflict_policy in ("rename", "overwrite", "skip") else "rename"
        self.existing_temp_file = existing_temp_file or ""
        self.existing_segments = list(existing_segments or [])
        self.expected_etag = (expected_etag or "").strip()
        self.expected_last_modified = (expected_last_modified or "").strip()
        self.preferred_filename = (preferred_filename or "").strip()
        self._new_destination = ("", "")
        self.expected_total = max(0, int(expected_total or 0))
        self.rate_limiter = rate_limiter
        self.host_limiter = host_limiter
        self.allow_media_fallback = allow_media_fallback
        self.on_segments_persist = on_segments_persist
        self._reserved_part = ""  # .part created by _resolve_paths and not reported to the manager yet

    def set_destination(self, folder: str = "", filename: str = ""):
        """Change where the file goes while it is downloading; used when the finished .part is moved into place."""
        with _PATH_RESERVE_LOCK:
            old = self._new_destination
            self._new_destination = (folder or old[0], filename or old[1])

    def _stopped(self) -> bool:
        return self.cancel_event.is_set() or self.pause_event.is_set()

    def _base_headers(self) -> Dict[str, str]:
        h = {
            "User-Agent": self.user_agent,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
        }
        for k, v in self.custom_headers.items():
            if k and v is not None:
                h[str(k)] = str(v)
        return h

    def _build_async_client(self, max_conns: int, *, use_http2: Optional[bool] = None) -> httpx.AsyncClient:
        limits = httpx.Limits(
            max_connections=max(8, max_conns + 4),
            max_keepalive_connections=max(8, max_conns),
            keepalive_expiry=30.0,
        )
        eff_h2 = is_http2_available() if use_http2 is None else bool(use_http2)
        eff_trust_env = False if (not self.proxy and _is_loopback_url(self.url)) else self.trust_env
        kw: Dict[str, Any] = {
            "follow_redirects": True,
            "trust_env": eff_trust_env,
            "http2": eff_h2,
            "timeout": httpx.Timeout(connect=20.0, read=45.0, write=30.0, pool=20.0),
            "headers": self._base_headers(),
            "limits": limits,
        }
        if self.proxy:
            kw["proxy"] = self.proxy
        try:
            return httpx.AsyncClient(**kw)
        except ImportError:
            kw["http2"] = False
            return httpx.AsyncClient(**kw)

    async def _interruptible_sleep(self, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while True:
            if self._stopped():
                return False
            rem = end - time.monotonic()
            if rem <= 0:
                return True
            await asyncio.sleep(min(0.05, rem))

    def _finalize_move(self, part_path: str, final_path: str) -> str:
        """
        Move the finished .part into place and return the path really used.
        Unless the policy is "overwrite", a file that appeared at the destination meanwhile is kept
        and the download gets a new unique name.
        """
        with _PATH_RESERVE_LOCK:
            new_dir, new_name = self._new_destination
        final_path = os.path.join(new_dir or os.path.dirname(os.path.abspath(final_path)),
                                  new_name or os.path.basename(final_path))
        final_dir = os.path.dirname(os.path.abspath(final_path))
        os.makedirs(final_dir, exist_ok=True)
        if self.conflict_policy == "overwrite":
            try:
                os.replace(part_path, final_path)
            except OSError:
                shutil.move(part_path, final_path)
            return final_path

        wanted = os.path.basename(final_path)
        for attempt in range(20):
            if os.path.exists(final_path):
                final_path = unique_filepath(final_dir, wanted, extra_dirs=[os.path.dirname(part_path)])
            try:
                os.rename(part_path, final_path)  # on Windows this never replaces an existing file
                break
            except FileExistsError:
                if attempt == 19:
                    raise
            except OSError:
                shutil.move(part_path, final_path)  # e.g. temp folder on another drive
                break
        if os.path.basename(final_path) != wanted:
            log.info("Task %s destination was taken meanwhile; saved under a new name", self.task_id[:8])
            self.sig_meta.emit(self.task_id, {
                "title": os.path.basename(final_path), "is_playlist": False, "n_entries": 1,
            })
        return final_path

    def _report_part(self, part_path: str):
        self._reserved_part = ""  # the manager knows the file from now on and reuses it
        self.sig_file.emit(self.task_id, part_path)

    def _drop_unused_reservation(self):
        """Remove the empty .part of a run that failed before using it; otherwise the next try is named "f (1)"."""
        path, self._reserved_part = self._reserved_part, ""
        try:
            if path and os.path.getsize(path) == 0:
                os.remove(path)
        except OSError:
            pass

    def _check_disk_space(self, target_dir: str, needed_bytes: int) -> bool:
        if needed_bytes <= 0:
            return True
        try:
            check_dir = target_dir if os.path.isdir(target_dir) else os.path.expanduser("~")
            free = shutil.disk_usage(check_dir).free
            return free >= (needed_bytes + 1024 * 1024)
        except Exception:
            return True

    def _resolve_paths(self, fname: str) -> Tuple[str, str, bool]:
        """
        Return (final_path, part_path, skip_existing).
        Preserves existing .part path when resuming.
        """
        if self.existing_temp_file and self.existing_temp_file.endswith(".part"):
            part_path = self.existing_temp_file
            os.makedirs(os.path.dirname(os.path.abspath(part_path)), exist_ok=True)
            base_name = os.path.basename(part_path[:-5])
            final_dir = self.download_dir
            os.makedirs(final_dir, exist_ok=True)
            stem, ext = os.path.splitext(fname)
            if self.preferred_filename and not re.fullmatch(
                    re.escape(stem) + r"( \(\d+\))?" + re.escape(ext), base_name, re.I):
                base_name = fname  # renamed by the user after this .part was created
            final_path = os.path.join(final_dir, base_name)
            return final_path, part_path, False

        os.makedirs(self.download_dir, exist_ok=True)
        part_dir = self.temp_dir if (self.temp_dir and os.path.isdir(self.temp_dir)) else self.download_dir
        os.makedirs(part_dir, exist_ok=True)
        fname = fit_filename(fname, self.download_dir, part_dir)

        with _PATH_RESERVE_LOCK:
            candidate = os.path.join(self.download_dir, fname)
            if self.conflict_policy == "skip" and os.path.isfile(candidate):
                return candidate, "", True
            if self.conflict_policy == "overwrite":
                final_path = candidate
                part_path = os.path.join(part_dir, os.path.basename(final_path) + ".part")
                return final_path, part_path, False
            extra_dirs = [part_dir] if os.path.normcase(part_dir) != os.path.normcase(self.download_dir) else None
            # Atomically reserve unique .part filename on disk so concurrent tasks with the
            # same filename never open/overwrite the same .part file ([WinError 32]).
            stem, ext = os.path.splitext(fname)
            final_path = unique_filepath(self.download_dir, fname, extra_dirs=extra_dirs)
            part_path = os.path.join(part_dir, os.path.basename(final_path) + ".part")
            for idx in range(1, 200):
                try:
                    fd = os.open(part_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.close(fd)
                    self._reserved_part = part_path
                    break
                except FileExistsError:
                    cand_name = f"{stem} ({idx}){ext}"
                    final_path = os.path.join(self.download_dir, cand_name)
                    part_path = os.path.join(part_dir, cand_name + ".part")
                except OSError:
                    break
            return final_path, part_path, False

    async def _async_probe(self, client: httpx.AsyncClient) -> Tuple[int, str, str, str, int, bool, str, str, str]:
        """
        Probe remote resource metadata using HEAD with a 1-byte Range GET fallback.
        Returns (status, final_url, mime, cd, total, accept_ranges, etag, last_modified, digest).
        """
        attempt = 0
        while attempt < self.SINGLE_MAX_RETRIES:
            attempt += 1
            if self._stopped():
                return 0, self.url, "", "", 0, False, "", "", ""
            try:
                resp = await client.head(self.url)
                status = resp.status_code
                final_url = str(resp.url)
                mime = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                cd = resp.headers.get("content-disposition") or ""
                cl = resp.headers.get("content-length", "")
                total = int(cl) if cl.isdigit() else 0
                accept_ranges = "bytes" in (resp.headers.get("accept-ranges") or "").lower()
                etag = (resp.headers.get("etag") or "").strip()
                last_mod = (resp.headers.get("last-modified") or "").strip()
                digest = _extract_http_digest(resp.headers)

                if status in (429, 500, 502, 503, 504) and attempt < self.SINGLE_MAX_RETRIES:
                    wait_s = compute_backoff_delay(
                        attempt,
                        base=0.8,
                        cap=30.0,
                        retry_after=resp.headers.get("retry-after", ""),
                    )
                    if not await self._interruptible_sleep(wait_s):
                        return 0, self.url, "", "", 0, False, "", "", ""
                    continue

                if status in (403, 405, 501) or (status < 400 and (total == 0 or not accept_ranges)):
                    try:
                        async with client.stream("GET", self.url, headers={"Range": "bytes=0-0"}) as g:
                            gs = g.status_code
                            if gs in (200, 206):
                                status = gs
                                final_url = str(g.url)
                                mime = (g.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                                cd = g.headers.get("content-disposition") or cd
                                etag = (g.headers.get("etag") or etag).strip()
                                last_mod = (g.headers.get("last-modified") or last_mod).strip()
                                digest = _extract_http_digest(g.headers) or digest
                                if gs == 206:
                                    accept_ranges = True
                                    cr_tot = _parse_total_from_content_range(g.headers.get("content-range", ""))
                                    if cr_tot > 0:
                                        total = cr_tot
                                else:
                                    gcl = g.headers.get("content-length", "")
                                    if gcl.isdigit():
                                        total = int(gcl)
                                    if "bytes" in (g.headers.get("accept-ranges") or "").lower():
                                        accept_ranges = True
                            elif gs >= 400 and status in (403, 405, 501):
                                status = gs
                    except (httpx.TimeoutException, httpx.TransportError):
                        if status in (403, 405, 501):
                            raise

                if status >= 400:
                    raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())
                return status, final_url, mime, cd, total, accept_ranges, etag, last_mod, digest
            except _HardHttpError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as e:
                if self._stopped():
                    return 0, self.url, "", "", 0, False, "", "", ""
                if attempt < self.SINGLE_MAX_RETRIES:
                    wait_s = compute_backoff_delay(attempt, base=0.7, cap=15.0)
                    if not await self._interruptible_sleep(wait_s):
                        return 0, self.url, "", "", 0, False, "", "", ""
                    continue
                raise e
        raise httpx.TransportError("Probe failed after retries")

    def _build_or_restore_segments(
        self, total: int, n_conns: int, part_path: str, etag: str, last_mod: str
    ) -> Tuple[List[SegmentState], bool]:
        """
        Restore valid persisted segments for Smart Resume, or create fresh equal segments.
        Returns (segments, is_resuming_existing_file).
        """
        if self.existing_segments and os.path.isfile(part_path):
            try:
                file_sz = os.path.getsize(part_path)
                restored = [SegmentState.from_dict(s) for s in self.existing_segments]
                covered = sum(s.length for s in restored)
                etag_ok = (not self.expected_etag or not etag or self.expected_etag == etag)
                # Note: if user called Refresh Download Address, expected_etag was cleared so size match suffices!
                lm_ok = (not self.expected_last_modified or not last_mod or self.expected_last_modified == last_mod)
                if file_sz == total and covered == total and etag_ok and lm_ok:
                    for s in restored:
                        s.downloaded = max(0, min(s.length, s.downloaded))
                        s.speed = 0.0
                        s.status = "done" if s.remaining == 0 else "pending"
                    log.info(
                        "Resuming task %s with %d saved segments (%d / %d bytes)",
                        self.task_id[:8], len(restored), sum(s.downloaded for s in restored), total,
                    )
                    return restored, True
            except Exception as e:
                log.warning("Could not restore saved segments for %s: %s", self.task_id[:8], e)

        # Fresh split across n_conns segments
        n_segs = max(1, min(n_conns, total // self.MIN_SPLIT_REMAINING or 1))
        chunk = total // n_segs
        segs: List[SegmentState] = []
        pos = 0
        for i in range(n_segs):
            end = (total - 1) if i == n_segs - 1 else (pos + chunk - 1)
            segs.append(SegmentState(index=i, start_byte=pos, end_byte=end, downloaded=0, status="pending"))
            pos = end + 1
        return segs, False

    async def _download_segmented(
        self,
        client: httpx.AsyncClient,
        final_url: str,
        final_path: str,
        part_path: str,
        total: int,
        etag: str,
        last_mod: str,
        n_conns: int,
    ):
        segments, resuming = self._build_or_restore_segments(total, n_conns, part_path, etag, last_mod)
        # From here on .part holds this version; an HTTP/1.1 fallback run must check against it
        self.expected_etag, self.expected_last_modified, self.expected_total = etag, last_mod, total
        already_done = sum(s.downloaded for s in segments)
        part_dir = os.path.dirname(os.path.abspath(part_path))
        final_dir = os.path.dirname(os.path.abspath(final_path))
        os.makedirs(part_dir, exist_ok=True)
        if not resuming:
            if not self._check_disk_space(part_dir, total):
                raise _UserError("Not enough free disk space")
            if os.path.splitdrive(part_dir)[0].lower() != os.path.splitdrive(final_dir)[0].lower():
                if not self._check_disk_space(final_dir, total):
                    raise _UserError("Not enough free disk space")
            with open(part_path, "wb") as f:
                _try_mark_windows_sparse(f)
                f.truncate(total)
        else:
            # Non-sparse NTFS .part already reserves `total` bytes on disk; only check remaining when sparse
            part_needed = max(0, total - already_done) if _is_windows_sparse_file(part_path) else 0
            if part_needed > 0 and not self._check_disk_space(part_dir, part_needed):
                raise _UserError("Not enough free disk space")
            if os.path.splitdrive(part_dir)[0].lower() != os.path.splitdrive(final_dir)[0].lower():
                if not self._check_disk_space(final_dir, total):
                    raise _UserError("Not enough free disk space")

        self._report_part(part_path)

        fo = open(part_path, "r+b")
        write_exec = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="caa_disk")
        loop = asyncio.get_running_loop()
        buffered_by_seg: Dict[int, int] = {s.index: 0 for s in segments}
        writing_by_seg: Dict[int, int] = {s.index: 0 for s in segments}
        recent_bytes = [0]
        fatal_error: List[BaseException] = []
        fallback_flag = [False]
        io_failed = [False]
        use_if_range = [_is_strong_etag(etag)]

        def _write_at(pos: int, payload: bytes):
            fo.seek(pos)
            fo.write(payload)

        def persist_segments_now():
            snap = [s.to_dict() for s in segments]
            self.existing_segments = snap  # lets an HTTP/1.1 fallback run continue from here
            if self.on_segments_persist:
                try:
                    self.on_segments_persist(self.task_id, snap)
                except Exception:
                    pass

        def claim_next_segment() -> Optional[SegmentState]:
            # 1) Pick any pending segment
            for s in segments:
                if s.status == "pending" and s.remaining > 0:
                    s.status = "active"
                    return s
            # 2) Dynamic Segmentation (Work-Stealing): split active segment with largest unclaimed bytes
            best: Optional[SegmentState] = None
            best_unclaimed = 0
            for s in segments:
                if s.status == "active":
                    in_flight = (
                        s.start_byte
                        + s.downloaded
                        + buffered_by_seg.get(s.index, 0)
                        + writing_by_seg.get(s.index, 0)
                    )
                    unclaimed = (s.end_byte + 1) - in_flight
                    if unclaimed > best_unclaimed:
                        best_unclaimed = unclaimed
                        best = s
            if best is not None and best_unclaimed >= self.MIN_SPLIT_REMAINING:
                in_flight = (
                    best.start_byte
                    + best.downloaded
                    + buffered_by_seg.get(best.index, 0)
                    + writing_by_seg.get(best.index, 0)
                )
                mid = in_flight + (best_unclaimed // 2)
                old_end = best.end_byte
                best.end_byte = mid - 1
                new_seg = SegmentState(
                    index=len(segments),
                    start_byte=mid,
                    end_byte=old_end,
                    downloaded=0,
                    status="active",
                )
                segments.append(new_seg)
                buffered_by_seg[new_seg.index] = 0
                writing_by_seg[new_seg.index] = 0
                log.debug(
                    "Task %s dynamic split seg#%d -> seg#%d [%d..%d]",
                    self.task_id[:8], best.index, new_seg.index, new_seg.start_byte, new_seg.end_byte,
                )
                return new_seg
            return None

        async def flush_buf(seg: SegmentState, buf: bytearray):
            if not buf:
                return
            if io_failed[0]:
                buf.clear()
                buffered_by_seg[seg.index] = 0
                return
            data = bytes(buf)
            n_write = len(data)
            buf.clear()
            buffered_by_seg[seg.index] = 0
            writing_by_seg[seg.index] = writing_by_seg.get(seg.index, 0) + n_write
            write_pos = seg.start_byte + seg.downloaded
            try:
                await loop.run_in_executor(write_exec, _write_at, write_pos, data)
                seg.downloaded += n_write
            except OSError as exc:
                io_failed[0] = True
                err_obj: BaseException = (
                    _UserError("Not enough free disk space")
                    if getattr(exc, "errno", None) == errno.ENOSPC
                    else exc
                )
                fatal_error.append(err_obj)
                raise
            finally:
                writing_by_seg[seg.index] = max(0, writing_by_seg.get(seg.index, 0) - n_write)

        async def run_segment(seg: SegmentState):
            buf = bytearray()
            attempt = 0
            seg_win_start = time.monotonic()
            seg_win_bytes = 0

            try:
                while seg.remaining > 0 and not self._stopped() and not fatal_error and not fallback_flag[0]:
                    attempt += 1
                    start_off = seg.current_offset
                    end_off = seg.end_byte
                    if start_off > end_off:
                        break
                    req_headers = {"Range": f"bytes={start_off}-{end_off}"}
                    sent_if_range = False
                    if use_if_range[0] and etag:
                        req_headers["If-Range"] = etag
                        sent_if_range = True
                    bytes_this_attempt = 0
                    slot_acquired = False
                    if self.host_limiter is not None:
                        slot_acquired = await self.host_limiter.acquire_async(
                            final_url, self.per_host_limit, should_stop=self._stopped, task_id=self.task_id
                        )
                        if not slot_acquired:
                            return

                    try:
                        async with client.stream("GET", final_url, headers=req_headers) as resp:
                            status = resp.status_code
                            if status in (200, 206) and _remote_file_changed(
                                status, resp.headers, total, etag, last_mod
                            ):
                                # Never mix bytes of two file versions: discard the .part and restart from zero
                                log.warning("Task %s remote file changed; restarting from zero", self.task_id[:8])
                                fallback_flag[0] = True
                                return
                            if status == 200 and (start_off > 0 or (start_off == 0 and end_off < total - 1)):
                                if sent_if_range:
                                    if use_if_range[0]:
                                        use_if_range[0] = False
                                        log.info(
                                            "Task %s server returned 200 with If-Range; retrying Range without If-Range",
                                            self.task_id[:8],
                                        )
                                    attempt = max(0, attempt - 1)
                                    continue
                                fallback_flag[0] = True
                                return
                            if status in (429, 500, 502, 503, 504):
                                if attempt < self.SEGMENT_MAX_RETRIES:
                                    wait_s = compute_backoff_delay(
                                        attempt,
                                        base=0.7,
                                        cap=30.0,
                                        retry_after=resp.headers.get("retry-after", ""),
                                    )
                                    if slot_acquired and self.host_limiter is not None:
                                        self.host_limiter.release(final_url, task_id=self.task_id)
                                        slot_acquired = False
                                    if not await self._interruptible_sleep(wait_s):
                                        return
                                    continue
                                raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())
                            if status >= 400:
                                raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())

                            async for chunk in resp.aiter_bytes(chunk_size=self.CHUNK_SIZE):
                                if self._stopped() or fatal_error or fallback_flag[0]:
                                    await flush_buf(seg, buf)
                                    return
                                if not chunk:
                                    continue

                                # Respect dynamic end_byte shrinkage atomically
                                allowed = (seg.end_byte + 1) - (seg.start_byte + seg.downloaded + len(buf))
                                if allowed <= 0:
                                    await flush_buf(seg, buf)
                                    return
                                if len(chunk) > allowed:
                                    chunk = chunk[:allowed]

                                n = len(chunk)
                                buf.extend(chunk)
                                buffered_by_seg[seg.index] = len(buf)
                                recent_bytes[0] += n
                                seg_win_bytes += n
                                bytes_this_attempt += n

                                now = time.monotonic()
                                if now - seg_win_start >= 0.4:
                                    seg.speed = seg_win_bytes / max(0.001, now - seg_win_start)
                                    seg_win_start = now
                                    seg_win_bytes = 0

                                if len(buf) >= self.WRITE_BUFFER_SIZE:
                                    await flush_buf(seg, buf)

                                if self.rate_limiter is not None:
                                    ok = await self.rate_limiter.acquire(n, should_stop=self._stopped)
                                    if not ok:
                                        await flush_buf(seg, buf)
                                        return

                                if (seg.start_byte + seg.downloaded + len(buf)) > seg.end_byte:
                                    await flush_buf(seg, buf)
                                    break

                            await flush_buf(seg, buf)
                            # Reset retry counter whenever forward progress was achieved
                            if bytes_this_attempt > 0:
                                attempt = 0
                            if seg.remaining == 0:
                                break
                            if attempt < self.SEGMENT_MAX_RETRIES:
                                if slot_acquired and self.host_limiter is not None:
                                    self.host_limiter.release(final_url, task_id=self.task_id)
                                    slot_acquired = False
                                if not await self._interruptible_sleep(compute_backoff_delay(max(1, attempt), base=0.4, cap=8.0)):
                                    return
                                continue
                            raise httpx.RemoteProtocolError(
                                f"Segment #{seg.index} ended early ({seg.remaining} bytes left)"
                            )
                    except _HardHttpError as e:
                        await flush_buf(seg, buf)
                        fatal_error.append(e)
                        return
                    except OSError:
                        # Disk write / ENOSPC already recorded in fatal_error by flush_buf
                        return
                    except (httpx.TimeoutException, httpx.TransportError) as e:
                        try:
                            await flush_buf(seg, buf)
                        except OSError:
                            return
                        if bytes_this_attempt > 0:
                            attempt = 0
                        if self._stopped() or fatal_error or fallback_flag[0]:
                            return
                        log.warning(
                            "Task %s seg#%d network error (attempt %d/%d): %s",
                            self.task_id[:8], seg.index, attempt, self.SEGMENT_MAX_RETRIES, e,
                        )
                        if attempt < self.SEGMENT_MAX_RETRIES:
                            if slot_acquired and self.host_limiter is not None:
                                self.host_limiter.release(final_url, task_id=self.task_id)
                                slot_acquired = False
                            if not await self._interruptible_sleep(compute_backoff_delay(max(1, attempt), base=0.6, cap=12.0)):
                                return
                            continue
                        fatal_error.append(e)
                        return
                    finally:
                        if slot_acquired and self.host_limiter is not None:
                            self.host_limiter.release(final_url, task_id=self.task_id)
                            slot_acquired = False
            finally:
                if buf and not io_failed[0]:
                    try:
                        await flush_buf(seg, buf)
                    except OSError:
                        pass
                else:
                    buf.clear()
                    buffered_by_seg[seg.index] = 0
                seg.speed = 0.0
                if seg.remaining == 0:
                    seg.status = "done"
                elif fatal_error:
                    seg.status = "error"
                else:
                    seg.status = "pending"

        async def worker_loop():
            while not self._stopped() and not fatal_error and not fallback_flag[0]:
                seg = claim_next_segment()
                if seg is None:
                    return
                await run_segment(seg)

        async def reporter_loop():
            last_emit = time.monotonic()
            last_save = last_emit
            smooth_speed = 0.0
            while not self._stopped() and not fatal_error and not fallback_flag[0]:
                await asyncio.sleep(self.PROGRESS_INTERVAL)
                now = time.monotonic()
                dt = max(0.001, now - last_emit)
                b = recent_bytes[0]
                recent_bytes[0] = 0
                inst = b / dt
                smooth_speed = inst if smooth_speed <= 0 else (0.35 * inst + 0.65 * smooth_speed)
                last_emit = now

                dl_bytes = sum(
                    s.downloaded + buffered_by_seg.get(s.index, 0) + writing_by_seg.get(s.index, 0)
                    for s in segments
                )
                dl_bytes = min(total, dl_bytes)
                active_cnt = sum(1 for s in segments if s.status == "active")
                pct = (100.0 * dl_bytes / total) if total > 0 else 0.0
                eta = int((total - dl_bytes) / smooth_speed) if (total > dl_bytes and smooth_speed > 1.0) else None
                snap = [s.to_dict() for s in segments]
                self.sig_progress.emit(self.task_id, {
                    "status": "downloading",
                    "downloaded": dl_bytes,
                    "total": total,
                    "speed": smooth_speed,
                    "eta": eta,
                    "percent": min(100.0, pct),
                    "active_connections": active_cnt,
                    "segments": snap,
                })
                if now - last_save >= self.SEGMENT_SAVE_INTERVAL:
                    last_save = now
                    persist_segments_now()

        # Emit initial snapshot immediately
        self.sig_progress.emit(self.task_id, {
            "status": "downloading",
            "downloaded": already_done,
            "total": total,
            "speed": 0.0,
            "eta": None,
            "percent": (100.0 * already_done / total) if total > 0 else 0.0,
            "active_connections": n_conns,
            "segments": [s.to_dict() for s in segments],
        })

        rep_task = asyncio.create_task(reporter_loop())
        workers = [asyncio.create_task(worker_loop()) for _ in range(n_conns)]
        try:
            await asyncio.gather(*workers)
        except asyncio.CancelledError:
            if not self._stopped():
                raise  # otherwise a silent server was cut off by _run_until_stopped: save the position below
        finally:
            rep_task.cancel()
            try:
                await rep_task
            except asyncio.CancelledError:
                pass
            write_exec.shutdown(wait=True)
            try:
                if not io_failed[0]:
                    fo.flush()
                    os.fsync(fo.fileno())
            except Exception:
                pass
            try:
                fo.close()
            except Exception:
                pass

        if fallback_flag[0]:
            raise _FallbackToSingle()

        if self.cancel_event.is_set():
            persist_segments_now()
            self.sig_error.emit(self.task_id, "canceled")
            return
        if self.pause_event.is_set():
            persist_segments_now()
            dl_bytes = sum(s.downloaded for s in segments)
            self.sig_progress.emit(self.task_id, {
                "status": "paused",
                "downloaded": dl_bytes,
                "total": total,
                "speed": 0.0,
                "eta": None,
                "percent": (100.0 * dl_bytes / total) if total > 0 else 0.0,
                "active_connections": 0,
                "segments": [s.to_dict() for s in segments],
            })
            return

        if fatal_error:
            persist_segments_now()
            raise fatal_error[0]

        dl_total = sum(s.downloaded for s in segments)
        if dl_total != total:
            persist_segments_now()
            raise httpx.RemoteProtocolError(f"Incomplete segmented download: {dl_total} of {total} bytes")

        final_path = self._finalize_move(part_path, final_path)
        if self.on_segments_persist:
            try:
                self.on_segments_persist(self.task_id, [])
            except Exception:
                pass
        final_size = os.path.getsize(final_path)
        self.sig_progress.emit(self.task_id, {
            "status": "finished",
            "downloaded": final_size,
            "total": final_size,
            "speed": 0.0,
            "eta": 0,
            "percent": 100.0,
            "active_connections": 0,
            "segments": [],
            "segments_count": len(segments),
        })
        log.info("Segmented download completed (%d segs): %s (%d bytes)", len(segments), final_path, final_size)
        self.sig_done.emit(self.task_id, final_path)

    async def _download_single_stream(
        self,
        client: httpx.AsyncClient,
        final_url: str,
        final_path: str,
        part_path: str,
        known_total: int,
        accept_ranges: bool,
        etag: str = "",
        last_mod: str = "",
    ):
        # Identity of the file version the bytes in .part belong to
        src_etag = self.expected_etag or etag
        src_last_mod = self.expected_last_modified or last_mod
        src_total = self.expected_total or known_total
        self.expected_etag, self.expected_last_modified, self.expected_total = src_etag, src_last_mod, src_total
        use_if_range = True
        start_fresh = False
        attempt = 0
        while attempt < self.SINGLE_MAX_RETRIES:
            attempt += 1
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
                return
            if self.pause_event.is_set():
                return

            resume_offset = 0
            # Guard: never treat a pre-allocated sparse/segmented .part file as sequentially downloaded!
            if accept_ranges and not start_fresh and part_path and os.path.isfile(part_path):
                if self.existing_segments or _is_windows_sparse_file(part_path):
                    try:
                        os.remove(part_path)
                    except OSError:
                        pass
                else:
                    try:
                        resume_offset = os.path.getsize(part_path)
                    except OSError:
                        resume_offset = 0

            req_headers = {}
            sent_if_range = False
            if resume_offset > 0:
                req_headers["Range"] = f"bytes={resume_offset}-"
                if use_if_range and _is_strong_etag(src_etag):
                    req_headers["If-Range"] = src_etag
                    sent_if_range = True

            bytes_this_attempt = 0
            slot_acquired = False
            if self.host_limiter is not None:
                slot_acquired = await self.host_limiter.acquire_async(
                    final_url, self.per_host_limit, should_stop=self._stopped, task_id=self.task_id
                )
                if not slot_acquired:
                    if self.cancel_event.is_set():
                        self.sig_error.emit(self.task_id, "canceled")
                    return
            try:
                async with client.stream("GET", final_url, headers=req_headers) as resp:
                    status = resp.status_code
                    changed = resume_offset > 0 and _remote_file_changed(
                        status, resp.headers, src_total, src_etag, src_last_mod
                    )
                    if status == 206 and changed:
                        log.warning("Task %s remote file changed; restarting from zero", self.task_id[:8])
                        start_fresh = True
                        attempt -= 1
                        continue
                    if status == 200 and sent_if_range and not changed:
                        # Quirky server: file is unchanged but If-Range is not supported; retry plain Range
                        use_if_range = False
                        attempt -= 1
                        continue
                    if status == 416 and resume_offset > 0:
                        srv_tot = _parse_total_from_content_range(resp.headers.get("content-range", ""))
                        if srv_tot == resume_offset and not changed and not self.existing_segments:
                            final_path = self._finalize_move(part_path, final_path)
                            self.sig_done.emit(self.task_id, final_path)
                            return
                        try:
                            if os.path.exists(part_path):
                                os.remove(part_path)
                        except OSError:
                            pass
                        continue

                    if status in (429, 500, 502, 503, 504) and attempt < self.SINGLE_MAX_RETRIES:
                        wait_s = compute_backoff_delay(
                            attempt,
                            base=0.8,
                            cap=30.0,
                            retry_after=resp.headers.get("retry-after", ""),
                        )
                        if slot_acquired and self.host_limiter is not None:
                            self.host_limiter.release(final_url, task_id=self.task_id)
                            slot_acquired = False
                        if not await self._interruptible_sleep(wait_s):
                            if self.cancel_event.is_set():
                                self.sig_error.emit(self.task_id, "canceled")
                            return
                        continue

                    if status >= 400:
                        raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())

                    if status == 206 and resume_offset > 0:
                        open_mode = "ab"
                        downloaded = resume_offset
                        total = _parse_total_from_content_range(resp.headers.get("content-range", "")) or known_total
                    else:
                        open_mode = "wb"
                        downloaded = 0
                        cl = resp.headers.get("content-length", "")
                        total = int(cl) if cl.isdigit() else (0 if changed else known_total)
                        start_fresh = False
                        src_total = total
                        src_etag = (resp.headers.get("etag") or "").strip()
                        src_last_mod = (resp.headers.get("last-modified") or "").strip()
                        self.expected_etag, self.expected_last_modified = src_etag, src_last_mod
                        self.expected_total = src_total
                        if (src_etag and src_etag != etag) or (src_last_mod and src_last_mod != last_mod):
                            # File changed after the probe: persist the validators of what is really being saved
                            self.sig_meta.emit(self.task_id, {
                                "title": os.path.basename(final_path),
                                "is_playlist": False,
                                "n_entries": 1,
                                "etag": src_etag,
                                "last_modified": src_last_mod,
                            })

                    if total > 0 and not self._check_disk_space(os.path.dirname(part_path), max(0, total - downloaded)):
                        raise _UserError("Not enough free disk space")

                    self._report_part(part_path)
                    last_emit = time.monotonic()
                    win_start = last_emit
                    win_bytes = 0
                    smooth_speed = 0.0

                    try:
                        with open(part_path, open_mode) as fo:
                            async for chunk in resp.aiter_bytes(chunk_size=self.CHUNK_SIZE):
                                if self.cancel_event.is_set():
                                    fo.flush()
                                    self.sig_error.emit(self.task_id, "canceled")
                                    return
                                if self.pause_event.is_set():
                                    fo.flush()
                                    return
                                if not chunk:
                                    continue

                                fo.write(chunk)
                                n = len(chunk)
                                downloaded += n
                                win_bytes += n
                                bytes_this_attempt += n

                                if self.rate_limiter is not None:
                                    ok = await self.rate_limiter.acquire(n, should_stop=self._stopped)
                                    if not ok:
                                        fo.flush()
                                        if self.cancel_event.is_set():
                                            self.sig_error.emit(self.task_id, "canceled")
                                        return

                                now = time.monotonic()
                                if now - last_emit >= self.PROGRESS_INTERVAL:
                                    dt = max(0.001, now - win_start)
                                    inst = win_bytes / dt
                                    smooth_speed = inst if smooth_speed <= 0 else (0.35 * inst + 0.65 * smooth_speed)
                                    win_start = now
                                    win_bytes = 0
                                    last_emit = now
                                    pct = (100.0 * downloaded / total) if total > 0 else 0.0
                                    eta = int((total - downloaded) / smooth_speed) if (total > downloaded and smooth_speed > 1.0) else None
                                    self.sig_progress.emit(self.task_id, {
                                        "status": "downloading",
                                        "downloaded": downloaded,
                                        "total": total,
                                        "speed": smooth_speed,
                                        "eta": eta,
                                        "percent": min(100.0, pct),
                                        "active_connections": 1,
                                        "segments": [],
                                    })
                            fo.flush()
                            os.fsync(fo.fileno())
                    except OSError as exc:
                        if getattr(exc, "errno", None) == errno.ENOSPC:
                            raise _UserError("Not enough free disk space")
                        raise

                    if self.cancel_event.is_set():
                        self.sig_error.emit(self.task_id, "canceled")
                        return
                    if self.pause_event.is_set():
                        return

                    if total > 0 and downloaded < total:
                        raise httpx.RemoteProtocolError(
                            f"Incomplete transfer: received {downloaded} of {total} bytes"
                        )

                    final_path = self._finalize_move(part_path, final_path)
                    final_size = os.path.getsize(final_path)
                    self.sig_progress.emit(self.task_id, {
                        "status": "finished",
                        "downloaded": final_size,
                        "total": final_size,
                        "speed": 0.0,
                        "eta": 0,
                        "percent": 100.0,
                        "active_connections": 0,
                        "segments": [],
                    })
                    log.info("Single-stream download completed: %s (%d bytes)", final_path, final_size)
                    self.sig_done.emit(self.task_id, final_path)
                    return

            except _HardHttpError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as e:
                if bytes_this_attempt > 0 and accept_ranges:
                    attempt = 0
                if self.cancel_event.is_set():
                    self.sig_error.emit(self.task_id, "canceled")
                    return
                if self.pause_event.is_set():
                    return
                if attempt < self.SINGLE_MAX_RETRIES:
                    if slot_acquired and self.host_limiter is not None:
                        self.host_limiter.release(final_url, task_id=self.task_id)
                        slot_acquired = False
                    if not await self._interruptible_sleep(compute_backoff_delay(max(1, attempt), base=0.8, cap=15.0)):
                        if self.cancel_event.is_set():
                            self.sig_error.emit(self.task_id, "canceled")
                        return
                    continue
                raise e
            finally:
                if slot_acquired and self.host_limiter is not None:
                    self.host_limiter.release(final_url, task_id=self.task_id)
                    slot_acquired = False

    async def _run_until_stopped(self):
        """A server that went silent must not delay pause / cancel until the read timeout."""
        main = asyncio.ensure_future(self._run_async())
        stopped_at = 0.0
        while not main.done():
            await asyncio.wait({main}, timeout=0.2)
            if self._stopped() and not main.done():
                stopped_at = stopped_at or time.monotonic()
                if time.monotonic() - stopped_at >= self.STOP_GRACE:
                    main.cancel()
                    break
        try:
            await main
        except asyncio.CancelledError:
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")

    async def _run_async(self, *, use_http2: Optional[bool] = None):
        n_conns = max(1, min(self.max_connections, self.per_host_limit))
        eff_h2 = is_http2_available() if use_http2 is None else bool(use_http2)
        try:
            async with self._build_async_client(n_conns, use_http2=eff_h2) as client:
                status, final_url, mime, cd, total, accept_ranges, etag, last_mod, digest = await self._async_probe(client)
                if self.cancel_event.is_set():
                    self.sig_error.emit(self.task_id, "canceled")
                    return
                if self.pause_event.is_set():
                    return
                if not _may_forward_credentials(self.url, final_url):
                    # Data requests go straight to final_url: never hand the user's login to another origin
                    for h in ("Authorization", "Cookie", "Proxy-Authorization"):
                        client.headers.pop(h, None)

                if self.allow_media_fallback and decide_engine(final_url, mime, cd) == "media":
                    log.info("Probe saw media/HTML (%s) for %s -> routing to media engine", mime, redact_url_secrets(self.url))
                    self.sig_fallback_media.emit(self.task_id)
                    return

                fname = resolve_http_filename(self.url, final_url, cd, mime)
                if self.preferred_filename:
                    server_ext = os.path.splitext(fname)[1]
                    fname = sanitize_filename(self.preferred_filename, fallback=fname)
                    if not os.path.splitext(fname)[1]:
                        fname += server_ext
                final_path, part_path, skip_existing = self._resolve_paths(fname)
                proto_lbl = "HTTP/2" if eff_h2 else "HTTP/1.1"
                self.sig_log.emit(
                    self.task_id,
                    f"Connected ({proto_lbl}, status={status}, size={total}, ranges={'yes' if accept_ranges else 'no'})",
                )
                if skip_existing:
                    sz = os.path.getsize(final_path)
                    self.sig_meta.emit(self.task_id, {
                        "title": os.path.basename(final_path),
                        "is_playlist": False,
                        "n_entries": 1,
                        "mime_type": mime,
                        "final_url": final_url,
                        "etag": etag,
                        "last_modified": last_mod,
                        "accept_ranges": accept_ranges,
                        "digest": digest,
                    })
                    self.sig_progress.emit(self.task_id, {
                        "status": "finished",
                        "downloaded": sz,
                        "total": sz,
                        "speed": 0.0,
                        "eta": 0,
                        "percent": 100.0,
                        "active_connections": 0,
                        "segments": [],
                    })
                    self.sig_done.emit(self.task_id, final_path)
                    return

                self.sig_meta.emit(self.task_id, {
                    "title": os.path.basename(final_path),
                    "is_playlist": False,
                    "n_entries": 1,
                    "mime_type": mime,
                    "final_url": final_url,
                    "etag": etag,
                    "last_modified": last_mod,
                    "accept_ranges": accept_ranges,
                    "digest": digest,
                })

                # An HTTP/1.1 fallback run must continue this .part instead of reserving another name
                self.existing_temp_file = part_path

                use_segmented = accept_ranges and total >= self.MIN_SEGMENT_TOTAL and (n_conns > 1 or bool(self.existing_segments))
                if use_segmented:
                    try:
                        await self._download_segmented(
                            client, final_url, final_path, part_path, total, etag, last_mod, n_conns
                        )
                        return
                    except _FallbackToSingle:
                        log.info("Task %s falling back to single-stream download", self.task_id[:8])
                        try:
                            if os.path.exists(part_path):
                                os.remove(part_path)
                        except OSError:
                            pass
                        self.existing_segments = []
                        if self.on_segments_persist:
                            self.on_segments_persist(self.task_id, [])

                await self._download_single_stream(client, final_url, final_path, part_path, total, accept_ranges, etag, last_mod)
        except httpx.ProtocolError as pe:
            if eff_h2 and not self._stopped():
                log.info("Task %s HTTP/2 protocol issue (%s); retrying over HTTP/1.1", self.task_id[:8], pe)
                self.sig_log.emit(self.task_id, "HTTP/2 protocol error detected; falling back to HTTP/1.1")
                await self._run_async(use_http2=False)
                return
            raise

    def run(self):
        if self.cancel_event.is_set():
            self.sig_error.emit(self.task_id, "canceled")
            return
        if self.pause_event.is_set():
            return
        if is_unsupported_ftp_url(self.url):
            self.sig_error.emit(self.task_id, FTP_UNSUPPORTED_ERROR)
            return
        try:
            try:
                asyncio.run(self._run_until_stopped())
            finally:
                self._drop_unused_reservation()
        except (_HardHttpError, _UserError) as e:
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
            elif not self.pause_event.is_set():
                log.warning("HTTP error for %s: %s", redact_url_secrets(self.url), e)
                self.sig_error.emit(self.task_id, str(e))
        except Exception as e:
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
            elif not self.pause_event.is_set():
                log.warning("HttpSegmentedWorker failed for %s: %s", redact_url_secrets(self.url), e)
                self.sig_error.emit(self.task_id, f"{type(e).__name__}: {e}"[:300])
