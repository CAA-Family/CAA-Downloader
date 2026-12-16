# -*- coding: utf-8 -*-
"""Thread-safe & asyncio-friendly Token-Bucket rate limiter (global + per-task live throttling)."""

import asyncio
import threading
import time
from typing import Callable, Optional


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

    @property
    def limit_kbps(self) -> int:
        with self._lock:
            return int(round(self._rate_bps / 1024.0))

    def set_limit_kbps(self, kbps: int):
        with self._lock:
            now = time.monotonic()
            self._refill_locked(now)
            self._rate_bps = max(0, int(kbps or 0)) * 1024.0
            if self._rate_bps > 0:
                self._capacity = max(65536.0, self._rate_bps * 0.5)
                self._tokens = min(self._tokens, self._capacity)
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

    def _reserve(self, n_bytes: int) -> float:
        """
        Consume `n_bytes` from bucket; return seconds caller should sleep before proceeding (0 if ready).
        """
        with self._lock:
            if self._rate_bps <= 0 or n_bytes <= 0:
                return 0.0
            now = time.monotonic()
            self._refill_locked(now)
            if self._tokens >= n_bytes:
                self._tokens -= n_bytes
                return 0.0
            deficit = n_bytes - self._tokens
            self._tokens = 0.0
            return deficit / self._rate_bps

    async def acquire(self, n_bytes: int, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """Async wait until `n_bytes` are permitted. Returns False if interrupted by `should_stop`."""
        wait = self._reserve(n_bytes)
        if wait <= 0:
            return True
        deadline = time.monotonic() + wait
        while True:
            if should_stop and should_stop():
                return False
            # If user raised or removed the cap mid-sleep, wake up promptly!
            with self._lock:
                if self._rate_bps <= 0:
                    return True
            rem = deadline - time.monotonic()
            if rem <= 0:
                return True
            await asyncio.sleep(min(0.05, rem))

    def acquire_sync(self, n_bytes: int, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """Synchronous wait until `n_bytes` are permitted. Returns False if interrupted."""
        wait = self._reserve(n_bytes)
        if wait <= 0:
            return True
        deadline = time.monotonic() + wait
        while True:
            if should_stop and should_stop():
                return False
            with self._lock:
                if self._rate_bps <= 0:
                    return True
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
        if self.task_bucket is not None:
            if not await self.task_bucket.acquire(n_bytes, should_stop):
                return False
        if self.queue_bucket is not None:
            if not await self.queue_bucket.acquire(n_bytes, should_stop):
                return False
        if self.global_bucket is not None:
            if not await self.global_bucket.acquire(n_bytes, should_stop):
                return False
        return True
