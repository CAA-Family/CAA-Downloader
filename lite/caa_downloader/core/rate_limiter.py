# -*- coding: utf-8 -*-
"""Thread-safe & asyncio-friendly Token-Bucket rate limiter (global + per-task live throttling)."""

import asyncio
import threading
import time
from typing import Callable, Dict, Optional
from urllib.parse import urlparse


class TokenBucket:
    """
    Smooth Token Bucket allowing live rate limit updates (set_limit_kbps) with zero connection drops.
    limit_kbps == 0 means unlimited (instant pass-through).
    """

    def __init__(self, limit_kbps: int = 0):
        self._lock = threading.Lock()
        self._rate_bps: float = max(0, int(limit_kbps or 0)) * 1024.0
        self._capacity: float = max(65536.0, self._rate_bps * 0.5) if self._rate_bps > 0 else 0.0
        self._tokens: float = self._capacity
        self._last_refill: float = time.monotonic()
        self._gen: int = 0

    @property
    def limit_kbps(self) -> int:
        with self._lock:
            return int(round(self._rate_bps / 1024.0))

    def set_limit_kbps(self, kbps: int):
        with self._lock:
            now = time.monotonic()
            self._refill_locked(now)
            self._rate_bps = max(0, int(kbps or 0)) * 1024.0
            self._gen += 1
            if self._rate_bps > 0:
                self._capacity = max(65536.0, self._rate_bps * 0.5)
                self._tokens = max(-self._capacity, min(self._tokens, self._capacity))
            else:
                self._capacity = 0.0
                self._tokens = 0.0

    def _refill_locked(self, now: float):
        if self._rate_bps <= 0:
            self._last_refill = now
            return
        dt = max(0.0, now - self._last_refill)
        if dt > 0:
            self._tokens = min(self._capacity, self._tokens + dt * self._rate_bps)
            self._last_refill = now

    def _reserve(self, n_bytes: int) -> tuple:
        """
        Consume `n_bytes` from bucket using debt accounting so concurrent streams serialize
        accurately; return `(wait_seconds, generation, rate_bps)`.
        """
        if self._rate_bps <= 0 or n_bytes <= 0:
            return 0.0, self._gen, 0.0
        with self._lock:
            rate = self._rate_bps
            if rate <= 0 or n_bytes <= 0:
                return 0.0, self._gen, 0.0
            now = time.monotonic()
            self._refill_locked(now)
            self._tokens -= n_bytes
            if self._tokens >= 0.0:
                return 0.0, self._gen, rate
            return (-self._tokens) / rate, self._gen, rate

    async def acquire(self, n_bytes: int, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """Async wait until `n_bytes` are permitted. Returns False if interrupted by `should_stop`."""
        if self._rate_bps <= 0 or n_bytes <= 0:
            return True
        wait, gen, orig_rate = self._reserve(n_bytes)
        if wait <= 0:
            return True
        deadline = time.monotonic() + wait
        while True:
            if should_stop and should_stop():
                return False
            # If user raised or removed the cap mid-sleep, adapt deadline promptly!
            cur_rate = self._rate_bps
            if cur_rate <= 0:
                return True
            if self._gen != gen and orig_rate > 0 and cur_rate > orig_rate:
                now = time.monotonic()
                rem_scaled = max(0.0, (deadline - now) * (orig_rate / cur_rate))
                deadline = now + rem_scaled
                gen = self._gen
                orig_rate = cur_rate
            rem = deadline - time.monotonic()
            if rem <= 0:
                return True
            await asyncio.sleep(min(0.05, rem))

    def acquire_sync(self, n_bytes: int, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """Synchronous wait until `n_bytes` are permitted. Returns False if interrupted."""
        if self._rate_bps <= 0 or n_bytes <= 0:
            return True
        wait, gen, orig_rate = self._reserve(n_bytes)
        if wait <= 0:
            return True
        deadline = time.monotonic() + wait
        while True:
            if should_stop and should_stop():
                return False
            cur_rate = self._rate_bps
            if cur_rate <= 0:
                return True
            if self._gen != gen and orig_rate > 0 and cur_rate > orig_rate:
                now = time.monotonic()
                rem_scaled = max(0.0, (deadline - now) * (orig_rate / cur_rate))
                deadline = now + rem_scaled
                gen = self._gen
                orig_rate = cur_rate
            rem = deadline - time.monotonic()
            if rem <= 0:
                return True
            time.sleep(min(0.05, rem))


class CompositeRateLimiter:
    """Enforces optional per-task, per-queue, and global TokenBuckets live."""

    def __init__(
        self,
        global_bucket: Optional[TokenBucket] = None,
        task_bucket: Optional[TokenBucket] = None,
        queue_bucket: Optional[TokenBucket] = None,
    ):
        self.global_bucket = global_bucket
        self.task_bucket = task_bucket
        self.queue_bucket = queue_bucket

    async def acquire(self, n_bytes: int, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        tb = self.task_bucket
        if tb is not None and tb._rate_bps > 0:
            if not await tb.acquire(n_bytes, should_stop):
                return False
        qb = self.queue_bucket
        if qb is not None and qb._rate_bps > 0:
            if not await qb.acquire(n_bytes, should_stop):
                return False
        gb = self.global_bucket
        if gb is not None and gb._rate_bps > 0:
            if not await gb.acquire(n_bytes, should_stop):
                return False
        return True


class HostConnectionLimiter:
    """
    Thread-safe, cross-event-loop global per-host concurrent connection semaphore.
    Ensures multiple simultaneous tasks targeting the same domain share `per_host_limit`
    without starvation (every active task is guaranteed at least 1 bootstrap connection
    immediately so a 2nd/3rd download on the same host never stalls at 0.0%).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._active: Dict[str, int] = {}
        self._by_task: Dict[tuple, int] = {}

    @staticmethod
    def normalize_host(url_or_host: str) -> str:
        s = (url_or_host or "").strip().lower()
        if not s:
            return ""
        if "://" in s:
            try:
                s = (urlparse(s).hostname or "").lower()
            except Exception:
                pass
        return s.rstrip(".")

    def try_acquire(self, url_or_host: str, limit: int, task_id: str = "") -> bool:
        key = self.normalize_host(url_or_host)
        if not key:
            return True
        cap = max(1, int(limit or 1))
        tid = str(task_id or "")
        with self._lock:
            cur = self._active.get(key, 0)
            if cur < cap:
                self._active[key] = cur + 1
                if tid:
                    tkey = (key, tid)
                    self._by_task[tkey] = self._by_task.get(tkey, 0) + 1
                return True
            # Starvation prevention: guarantee 1 bootstrap connection for any newly started task on this host
            if tid:
                tkey = (key, tid)
                if self._by_task.get(tkey, 0) == 0:
                    self._active[key] = cur + 1
                    self._by_task[tkey] = 1
                    return True
            return False

    async def acquire_async(
        self,
        url_or_host: str,
        limit: int,
        should_stop: Optional[Callable[[], bool]] = None,
        task_id: str = "",
    ) -> bool:
        key = self.normalize_host(url_or_host)
        if not key:
            return True
        while True:
            if should_stop and should_stop():
                return False
            if self.try_acquire(key, limit, task_id=task_id):
                return True
            await asyncio.sleep(0.03)

    def release(self, url_or_host: str, task_id: str = "") -> None:
        key = self.normalize_host(url_or_host)
        if not key:
            return
        tid = str(task_id or "")
        with self._lock:
            cur = self._active.get(key, 0)
            if cur <= 1:
                self._active.pop(key, None)
            else:
                self._active[key] = cur - 1
            if tid:
                tkey = (key, tid)
                tcur = self._by_task.get(tkey, 0)
                if tcur <= 1:
                    self._by_task.pop(tkey, None)
                else:
                    self._by_task[tkey] = tcur - 1

    def active_count(self, url_or_host: str) -> int:
        key = self.normalize_host(url_or_host)
        if not key:
            return 0
        with self._lock:
            return int(self._active.get(key, 0))
