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
import json
import mimetypes
import os
import shutil
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from caa_downloader.constants import DEFAULT_USER_AGENT
from caa_downloader.core.models import SegmentState
from caa_downloader.core.rate_limiter import CompositeRateLimiter
from caa_downloader.core.url_router import classify_file_category, decide_engine, url_filename
from caa_downloader.engines.base import BaseDownloadWorker
from caa_downloader.storage.logger import get_logger
from caa_downloader.utils import parse_content_disposition, sanitize_filename, unique_filepath

log = get_logger("engines.http_segmented")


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
    headers = {
        "User-Agent": (user_agent or "").strip() or DEFAULT_USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
    }
    if custom_headers:
        for k, v in custom_headers.items():
            if k and v is not None:
                headers[str(k)] = str(v)

    client_kw: Dict[str, Any] = {
        "follow_redirects": True,
        "trust_env": trust_env,
        "timeout": httpx.Timeout(connect=timeout, read=timeout, write=timeout, pool=timeout),
        "headers": headers,
    }
    if proxy:
        client_kw["proxy"] = proxy

    try:
        with httpx.Client(**client_kw) as client:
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
            )
    except Exception as e:
        return ProbeResult(ok=False, url=url, error=f"{type(e).__name__}: {e}"[:260])


class _FallbackToSingle(Exception):
    """Internal signal when a server stops honoring Range requests mid-transfer."""


class _HardHttpError(Exception):
    """Non-retryable HTTP error (e.g., 401/403/404)."""


class HttpSegmentedWorker(BaseDownloadWorker):
    """
    IDM-grade multi-connection HTTP/HTTPS download worker powered by httpx[socks] + asyncio.
    """

    CHUNK_SIZE = 64 * 1024
    WRITE_BUFFER_SIZE = 256 * 1024        # 256 KB buffered disk flush per segment
    MIN_SEGMENT_TOTAL = 256 * 1024        # files >= 256 KB use multi-connection segmentation
    MIN_SPLIT_REMAINING = 128 * 1024      # dynamic work-stealing threshold
    SEGMENT_MAX_RETRIES = 4
    SINGLE_MAX_RETRIES = 3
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
        rate_limiter: Optional[CompositeRateLimiter] = None,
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
        self.rate_limiter = rate_limiter
        self.allow_media_fallback = allow_media_fallback
        self.on_segments_persist = on_segments_persist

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

    def _build_async_client(self, max_conns: int) -> httpx.AsyncClient:
        limits = httpx.Limits(
            max_connections=max(4, max_conns + 2),
            max_keepalive_connections=max(4, max_conns),
        )
        kw: Dict[str, Any] = {
            "follow_redirects": True,
            "trust_env": self.trust_env,
            "timeout": httpx.Timeout(connect=20.0, read=30.0, write=30.0, pool=15.0),
            "headers": self._base_headers(),
            "limits": limits,
        }
        if self.proxy:
            kw["proxy"] = self.proxy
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

    @staticmethod
    def _finalize_move(part_path: str, final_path: str):
        os.makedirs(os.path.dirname(os.path.abspath(final_path)), exist_ok=True)
        try:
            os.replace(part_path, final_path)
        except OSError:
            shutil.move(part_path, final_path)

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
            base_name = os.path.basename(part_path[:-5])
            final_dir = self.download_dir
            final_path = os.path.join(final_dir, base_name)
            return final_path, part_path, False

        os.makedirs(self.download_dir, exist_ok=True)
        candidate = os.path.join(self.download_dir, fname)
        if self.conflict_policy == "skip" and os.path.isfile(candidate):
            return candidate, "", True
        if self.conflict_policy == "overwrite":
            final_path = candidate
        else:
            final_path = unique_filepath(self.download_dir, fname)

        part_dir = self.temp_dir if (self.temp_dir and os.path.isdir(self.temp_dir)) else os.path.dirname(final_path)
        os.makedirs(part_dir, exist_ok=True)
        part_path = os.path.join(part_dir, os.path.basename(final_path) + ".part")
        return final_path, part_path, False

    async def _async_probe(self, client: httpx.AsyncClient) -> Tuple[int, str, str, str, int, bool, str, str]:
        """
        Probe remote resource metadata using HEAD with a 1-byte Range GET fallback.
        Returns (status, final_url, mime, cd, total, accept_ranges, etag, last_modified).
        """
        attempt = 0
        while attempt < self.SINGLE_MAX_RETRIES:
            attempt += 1
            if self._stopped():
                return 0, self.url, "", "", 0, False, "", ""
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

                if status in (429, 500, 502, 503, 504) and attempt < self.SINGLE_MAX_RETRIES:
                    wait_s = min(10.0, float(attempt * 1.5))
                    ra = resp.headers.get("retry-after", "")
                    if ra.isdigit():
                        wait_s = min(30.0, max(0.5, float(int(ra))))
                    if not await self._interruptible_sleep(wait_s):
                        return 0, self.url, "", "", 0, False, "", ""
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
                return status, final_url, mime, cd, total, accept_ranges, etag, last_mod
            except _HardHttpError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as e:
                if self._stopped():
                    return 0, self.url, "", "", 0, False, "", ""
                if attempt < self.SINGLE_MAX_RETRIES:
                    if not await self._interruptible_sleep(float(attempt * 1.0)):
                        return 0, self.url, "", "", 0, False, "", ""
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
        already_done = sum(s.downloaded for s in segments)
        if not resuming:
            if not self._check_disk_space(os.path.dirname(part_path), total):
                raise OSError("Not enough free disk space")
            with open(part_path, "wb") as f:
                f.truncate(total)
        else:
            if not self._check_disk_space(os.path.dirname(part_path), max(0, total - already_done)):
                raise OSError("Not enough free disk space")

        self.sig_file.emit(self.task_id, part_path)

        fo = open(part_path, "r+b")
        file_lock = threading.Lock()
        buffered_by_seg: Dict[int, int] = {s.index: 0 for s in segments}
        recent_bytes = [0]
        fatal_error: List[BaseException] = []
        fallback_flag = [False]

        def persist_segments_now():
            if self.on_segments_persist:
                snap = [s.to_dict() for s in segments]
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
                    in_flight = s.start_byte + s.downloaded + buffered_by_seg.get(s.index, 0)
                    unclaimed = (s.end_byte + 1) - in_flight
                    if unclaimed > best_unclaimed:
                        best_unclaimed = unclaimed
                        best = s
            if best is not None and best_unclaimed >= self.MIN_SPLIT_REMAINING:
                in_flight = best.start_byte + best.downloaded + buffered_by_seg.get(best.index, 0)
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
                log.debug(
                    "Task %s dynamic split seg#%d -> seg#%d [%d..%d]",
                    self.task_id[:8], best.index, new_seg.index, new_seg.start_byte, new_seg.end_byte,
                )
                return new_seg
            return None

        def flush_buf(seg: SegmentState, buf: bytearray):
            if not buf:
                return
            write_pos = seg.start_byte + seg.downloaded
            data = bytes(buf)
            with file_lock:
                fo.seek(write_pos)
                fo.write(data)
            seg.downloaded += len(data)
            buf.clear()
            buffered_by_seg[seg.index] = 0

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
                    if etag:
                        req_headers["If-Range"] = etag

                    try:
                        async with client.stream("GET", final_url, headers=req_headers) as resp:
                            status = resp.status_code
                            if status == 200 and start_off > 0:
                                fallback_flag[0] = True
                                return
                            if status == 200 and start_off == 0 and end_off < total - 1:
                                fallback_flag[0] = True
                                return
                            if status in (429, 500, 502, 503, 504):
                                if attempt < self.SEGMENT_MAX_RETRIES:
                                    wait_s = min(10.0, float(attempt * 1.2))
                                    ra = resp.headers.get("retry-after", "")
                                    if ra.isdigit():
                                        wait_s = min(30.0, max(0.3, float(int(ra))))
                                    if not await self._interruptible_sleep(wait_s):
                                        return
                                    continue
                                raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())
                            if status >= 400:
                                raise _HardHttpError(f"HTTP {status} {resp.reason_phrase or 'HTTP Error'}".strip())

                            async for chunk in resp.aiter_bytes(chunk_size=self.CHUNK_SIZE):
                                if self._stopped() or fatal_error or fallback_flag[0]:
                                    flush_buf(seg, buf)
                                    return
                                if not chunk:
                                    continue

                                # Respect dynamic end_byte shrinkage atomically
                                allowed = (seg.end_byte + 1) - (seg.start_byte + seg.downloaded + len(buf))
                                if allowed <= 0:
                                    flush_buf(seg, buf)
                                    return
                                if len(chunk) > allowed:
                                    chunk = chunk[:allowed]

                                n = len(chunk)
                                buf.extend(chunk)
                                buffered_by_seg[seg.index] = len(buf)
                                recent_bytes[0] += n
                                seg_win_bytes += n

                                now = time.monotonic()
                                if now - seg_win_start >= 0.4:
                                    seg.speed = seg_win_bytes / max(0.001, now - seg_win_start)
                                    seg_win_start = now
                                    seg_win_bytes = 0

                                if len(buf) >= self.WRITE_BUFFER_SIZE:
                                    flush_buf(seg, buf)

                                if self.rate_limiter is not None:
                                    ok = await self.rate_limiter.acquire(n, should_stop=self._stopped)
                                    if not ok:
                                        flush_buf(seg, buf)
                                        return

                                if (seg.start_byte + seg.downloaded + len(buf)) > seg.end_byte:
                                    flush_buf(seg, buf)
                                    break

                            flush_buf(seg, buf)
                            # Reset retry counter if progress was made
                            if seg.remaining == 0:
                                break
                            if attempt < self.SEGMENT_MAX_RETRIES:
                                if not await self._interruptible_sleep(0.4 * attempt):
                                    return
                                continue
                            raise httpx.RemoteProtocolError(
                                f"Segment #{seg.index} ended early ({seg.remaining} bytes left)"
                            )
                    except _HardHttpError as e:
                        flush_buf(seg, buf)
                        fatal_error.append(e)
                        return
                    except (httpx.TimeoutException, httpx.TransportError) as e:
                        flush_buf(seg, buf)
                        if self._stopped() or fatal_error or fallback_flag[0]:
                            return
                        log.warning(
                            "Task %s seg#%d network error (attempt %d/%d): %s",
                            self.task_id[:8], seg.index, attempt, self.SEGMENT_MAX_RETRIES, e,
                        )
                        if attempt < self.SEGMENT_MAX_RETRIES:
                            if not await self._interruptible_sleep(min(6.0, 0.7 * attempt)):
                                return
                            continue
                        fatal_error.append(e)
                        return
            finally:
                flush_buf(seg, buf)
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

                dl_bytes = sum(s.downloaded + buffered_by_seg.get(s.index, 0) for s in segments)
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
        finally:
            rep_task.cancel()
            try:
                await rep_task
            except asyncio.CancelledError:
                pass
            try:
                with file_lock:
                    fo.flush()
                    os.fsync(fo.fileno())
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

        self._finalize_move(part_path, final_path)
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
    ):
        attempt = 0
        while attempt < self.SINGLE_MAX_RETRIES:
            attempt += 1
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
                return
            if self.pause_event.is_set():
                return

            resume_offset = 0
            if accept_ranges and part_path and os.path.isfile(part_path):
                try:
                    resume_offset = os.path.getsize(part_path)
                except OSError:
                    resume_offset = 0

            req_headers = {}
            if resume_offset > 0:
                req_headers["Range"] = f"bytes={resume_offset}-"

            try:
                async with client.stream("GET", final_url, headers=req_headers) as resp:
                    status = resp.status_code
                    if status == 416 and resume_offset > 0:
                        srv_tot = _parse_total_from_content_range(resp.headers.get("content-range", ""))
                        if srv_tot == resume_offset:
                            self._finalize_move(part_path, final_path)
                            self.sig_done.emit(self.task_id, final_path)
                            return
                        try:
                            if os.path.exists(part_path):
                                os.remove(part_path)
                        except OSError:
                            pass
                        continue

                    if status in (429, 500, 502, 503, 504) and attempt < self.SINGLE_MAX_RETRIES:
                        wait_s = min(10.0, float(attempt * 1.5))
                        ra = resp.headers.get("retry-after", "")
                        if ra.isdigit():
                            wait_s = min(30.0, max(0.5, float(int(ra))))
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
                        total = int(cl) if cl.isdigit() else known_total

                    if total > 0 and not self._check_disk_space(os.path.dirname(part_path), max(0, total - downloaded)):
                        raise OSError("Not enough free disk space")

                    self.sig_file.emit(self.task_id, part_path)
                    last_emit = time.monotonic()
                    win_start = last_emit
                    win_bytes = 0
                    smooth_speed = 0.0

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

                    if self.cancel_event.is_set():
                        self.sig_error.emit(self.task_id, "canceled")
                        return
                    if self.pause_event.is_set():
                        return

                    if total > 0 and downloaded < total:
                        raise httpx.RemoteProtocolError(
                            f"Incomplete transfer: received {downloaded} of {total} bytes"
                        )

                    self._finalize_move(part_path, final_path)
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
                if self.cancel_event.is_set():
                    self.sig_error.emit(self.task_id, "canceled")
                    return
                if self.pause_event.is_set():
                    return
                if attempt < self.SINGLE_MAX_RETRIES:
                    if not await self._interruptible_sleep(float(attempt * 1.2)):
                        if self.cancel_event.is_set():
                            self.sig_error.emit(self.task_id, "canceled")
                        return
                    continue
                raise e

    async def _run_async(self):
        n_conns = max(1, min(self.max_connections, self.per_host_limit))
        async with self._build_async_client(n_conns) as client:
            status, final_url, mime, cd, total, accept_ranges, etag, last_mod = await self._async_probe(client)
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
                return
            if self.pause_event.is_set():
                return

            if self.allow_media_fallback and decide_engine(final_url, mime, cd) == "media":
                log.info("Probe saw HTML page (%s) for %s", mime, self.url)
                self.sig_fallback_media.emit(self.task_id)
                return

            fname = resolve_http_filename(self.url, final_url, cd, mime)
            final_path, part_path, skip_existing = self._resolve_paths(fname)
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
            })

            use_segmented = accept_ranges and total >= self.MIN_SEGMENT_TOTAL and n_conns > 1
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
                    if self.on_segments_persist:
                        self.on_segments_persist(self.task_id, [])

            await self._download_single_stream(client, final_url, final_path, part_path, total, accept_ranges)

    def run(self):
        if self.cancel_event.is_set():
            self.sig_error.emit(self.task_id, "canceled")
            return
        if self.pause_event.is_set():
            return
        try:
            asyncio.run(self._run_async())
        except _HardHttpError as e:
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
            elif not self.pause_event.is_set():
                log.warning("HTTP error for %s: %s", self.url, e)
                self.sig_error.emit(self.task_id, str(e))
        except Exception as e:
            if self.cancel_event.is_set():
                self.sig_error.emit(self.task_id, "canceled")
            elif not self.pause_event.is_set():
                log.warning("HttpSegmentedWorker failed for %s: %s", self.url, e)
                self.sig_error.emit(self.task_id, f"{type(e).__name__}: {e}"[:300])
