# -*- coding: utf-8 -*-
"""Single-queue multi-connection HTTP/HTTPS DownloadManager for CAA Downloader Lite."""

import json
import os
import threading
import time
import uuid
from typing import Dict, List, Optional, Tuple

from PySide6 import QtCore

from caa_downloader.core.models import DownloadTask, EngineType, TaskStatus
from caa_downloader.core.net_rules import proxy_decision_pending, proxy_rule_for_url
from caa_downloader.core.rate_limiter import CompositeRateLimiter, HostConnectionLimiter, TokenBucket
from caa_downloader.core.reliability import ReliabilityMixin
from caa_downloader.core.url_router import url_filename
from caa_downloader.engines.base import BaseDownloadWorker
from caa_downloader.engines.http_segmented import HttpSegmentedWorker, probe_url_head
from caa_downloader.storage.config import ConfigManager, HistoryEntry
from caa_downloader.storage.logger import get_logger
from caa_downloader.utils import (
    get_proxy_from_browser,
    normalize_url,
    sanitize_proxy_string,
    strip_ansi,
)

log = get_logger("core.manager")


class DownloadManager(ReliabilityMixin, QtCore.QObject):
    sig_task_updated = QtCore.Signal(str)
    sig_task_added = QtCore.Signal(str)
    sig_task_removed = QtCore.Signal(str)
    sig_queue_state = QtCore.Signal(bool)
    sig_network_waiting = QtCore.Signal(str)  # task_id
    sig_file_moved = QtCore.Signal(str, bool, str)  # task_id, ok, error

    _DB_PROGRESS_SAVE_INTERVAL = 2.0

    def __init__(self, config: ConfigManager):
        super().__init__()
        self.config = config
        self.tasks: Dict[str, DownloadTask] = {}
        self._active_workers: Dict[str, BaseDownloadWorker] = {}
        self._pause_events: Dict[str, threading.Event] = {}
        self._cancel_events: Dict[str, threading.Event] = {}
        self._task_rate_buckets: Dict[str, TokenBucket] = {}
        self.global_rate_bucket = TokenBucket(config.settings.global_rate_limit_kbps)
        self.host_limiter = HostConnectionLimiter()
        self._last_db_save: Dict[str, float] = {}
        self._manual_run_ids = set()
        self._pending_file_deletes: Dict[str, List[str]] = {}  # removed tasks whose worker is still stopping
        self._worker_started_at: Dict[str, float] = {}
        self._worker_finished_at: Dict[str, float] = {}
        self.queue_running: bool = True
        self._init_reliability()

        self._load_persisted_tasks()

        self._concurrency_timer = QtCore.QTimer()
        self._concurrency_timer.setInterval(500)
        self._concurrency_timer.timeout.connect(self._tick)
        self._concurrency_timer.start()

    def _load_persisted_tasks(self):
        try:
            rows = self.config.db.load_tasks()
        except Exception as e:
            log.error("Failed to load tasks: %s", e)
            return
        for row in rows:
            try:
                task = DownloadTask.from_db_dict(row)
                task.segments_snapshot = self.config.db.load_segments(task.id)
                self.tasks[task.id] = task
                if row.get("status") == TaskStatus.DOWNLOADING:
                    self._persist_task(task, force=True)
            except Exception as e:
                log.warning("Skipping corrupt task row: %s", e)

    def _persist_task(self, task: DownloadTask, force: bool = False):
        now = time.monotonic()
        if not force and (now - self._last_db_save.get(task.id, 0.0)) < self._DB_PROGRESS_SAVE_INTERVAL:
            return
        self._last_db_save[task.id] = now
        try:
            self.config.db.upsert_task(task.to_db_dict())
        except Exception as e:
            log.error("Failed to persist task %s: %s", task.id, e)

    def _persist_segments(self, task_id: str, segments: List[dict]):
        if self._segments_of_removed(task_id, segments):
            return
        try:
            self.config.db.save_segments(task_id, segments)
        except Exception as e:
            log.error("Failed to persist segments for %s: %s", task_id, e)

    def find_duplicate(self, url: str) -> Optional[DownloadTask]:
        norm = normalize_url(url).strip()
        for t in self.tasks.values():
            if t.url == norm or (t.final_url and t.final_url == norm):
                return t
        return None

    def set_global_rate_limit(self, kbps: int):
        kbps = max(0, int(kbps or 0))
        self.config.settings.global_rate_limit_kbps = kbps
        self.global_rate_bucket.set_limit_kbps(kbps)

    def _get_task_bucket(self, task: DownloadTask) -> TokenBucket:
        b = self._task_rate_buckets.get(task.id)
        if b is None:
            b = TokenBucket(task.rate_limit_kbps)
            self._task_rate_buckets[task.id] = b
        else:
            b.set_limit_kbps(task.rate_limit_kbps)
        return b

    def _wake_concurrency_timer(self):
        if self._concurrency_timer.isActive() and self._concurrency_timer.interval() != 500:
            self._concurrency_timer.setInterval(500)

    def add_task(
        self,
        url: str,
        rate_limit_kbps: Optional[int] = None,
        *,
        save_dir: str = "",
        title: str = "",
        total: int = 0,
        custom_headers: Optional[Dict[str, str]] = None,
        max_connections: int = 0,
        paused: bool = False,
        immediate: bool = False,
        filename: str = "",
    ) -> str:
        norm_url = normalize_url(url).strip()
        tid = str(uuid.uuid4())
        initial_title = (title or "").strip() or url_filename(norm_url)
        headers_json = json.dumps(custom_headers, ensure_ascii=False) if custom_headers else ""
        t = DownloadTask(
            id=tid,
            url=norm_url,
            title=initial_title,
            status=TaskStatus.PAUSED if paused else TaskStatus.QUEUED,
            engine=EngineType.DIRECT,
            save_dir=(save_dir or "").strip(),
            queue_name="main",
            rate_limit_kbps=0 if rate_limit_kbps is None else max(0, int(rate_limit_kbps)),
            max_connections=max(0, int(max_connections or 0)),
            custom_headers_json=headers_json,
            total=max(0, int(total or 0)),
            added_time=time.time(),
        )
        if immediate and not paused:
            self._manual_run_ids.add(tid)
            t.append_log("Task queued for immediate start")
        elif not paused and not self.queue_running:
            t.append_log("Waiting in stopped queue (click Start Queue or Resume to begin)")
        else:
            t.append_log("Task queued in Main Queue")
        if filename.strip():
            self._set_task_meta(t, "_caa_filename", filename.strip())
        self.tasks[tid] = t
        self._persist_task(t, force=True)
        self._wake_concurrency_timer()
        self.sig_task_added.emit(tid)
        return tid

    def remove_task(self, task_id: str, delete_file: bool = False):
        if task_id in self.tasks:
            self._remember_removed(self.tasks[task_id], delete_file)
        self.cancel_task(task_id)
        task = self.tasks.get(task_id)
        if not task:
            return
        if delete_file:
            paths = [task.filepath, task.last_temp_file]
            if task_id in self._active_workers:
                # The worker still has the file open: delete once it has stopped (see _tick / shutdown)
                self._pending_file_deletes[task_id] = paths
            else:
                self._delete_files(paths)
        self.tasks.pop(task_id, None)
        self._manual_run_ids.discard(task_id)
        self._worker_started_at.pop(task_id, None)
        self._worker_finished_at.pop(task_id, None)
        self._last_db_save.pop(task_id, None)
        self._task_rate_buckets.pop(task_id, None)
        try:
            self.config.db.delete_task(task_id)
        except Exception as e:
            log.error("Failed to delete task %s: %s", task_id, e)
        self.sig_task_removed.emit(task_id)

    def _delete_files(self, paths: List[str]):
        for p in dict.fromkeys(p for p in paths if p):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError as e:
                    log.warning("Could not delete %s: %s", p, e)

    def _flush_pending_deletes(self, task_id: str):
        """Delete the files of a removed task after its worker stopped, except files another task uses by now."""
        paths = self._pending_file_deletes.pop(task_id, [])
        in_use = {
            os.path.normcase(os.path.abspath(p))
            for t in self.tasks.values() for p in (t.filepath, t.last_temp_file) if p
        }
        self._delete_files([p for p in paths if p and os.path.normcase(os.path.abspath(p)) not in in_use])

    def pause_task(self, task_id: str):
        self._manual_run_ids.discard(task_id)
        if task_id in self._pause_events:
            self._pause_events[task_id].set()
        task = self.tasks.get(task_id)
        if task and task.status in (TaskStatus.DOWNLOADING, TaskStatus.QUEUED):
            task.status = TaskStatus.PAUSED
            task.speed = 0.0
            task.eta = None
            task.active_connections = 0
            self._persist_task(task, force=True)
            self._wake_concurrency_timer()
            self.sig_task_updated.emit(task_id)

    def resume_task(self, task_id: str, *, manual: bool = True):
        self._net_wait.pop(task_id, None)
        if task_id in self._pause_events and not getattr(self._active_workers.get(task_id), "_caa_superseded", False):
            self._pause_events[task_id].clear()
        old_worker, cancel_ev = self._active_workers.get(task_id), self._cancel_events.get(task_id)
        if old_worker is not None and cancel_ev is not None and cancel_ev.is_set():
            # The canceled worker is still exiting: ignore its outcome; _tick starts a new one when it is gone
            old_worker._caa_superseded = True
        task = self.tasks.get(task_id)
        if task and task.status in (TaskStatus.PAUSED, TaskStatus.ERROR, TaskStatus.CANCELED, TaskStatus.QUEUED):
            if manual:
                self._manual_run_ids.add(task_id)
            task.status = TaskStatus.QUEUED
            task.error_message = task.error_code = ""
            task.notified = False
            self._persist_task(task, force=True)
            self._wake_concurrency_timer()
            self.sig_task_updated.emit(task_id)

    def is_retry_pending(self, _task_id: str) -> bool:
        return False  # this edition does not repeat failed downloads by itself

    def cancel_task(self, task_id: str):
        self._net_wait.pop(task_id, None)
        self._manual_run_ids.discard(task_id)
        if task_id in self._cancel_events:
            self._cancel_events[task_id].set()
        task = self.tasks.get(task_id)
        if task and task.status in (TaskStatus.DOWNLOADING, TaskStatus.QUEUED, TaskStatus.PAUSED):
            task.status = TaskStatus.CANCELED
            task.speed = 0.0
            task.eta = None
            task.active_connections = 0
            self._persist_task(task, force=True)
            self._wake_concurrency_timer()
            self.sig_task_updated.emit(task_id)

    def pause_all(self):
        for tid in list(self.tasks.keys()):
            self.pause_task(tid)

    def clear_completed(self):
        for tid in [k for k, t in self.tasks.items() if t.status == TaskStatus.COMPLETED]:
            self.remove_task(tid, delete_file=False)

    def set_task_rate_limit(self, task_id: str, kbps: int):
        task = self.tasks.get(task_id)
        if not task:
            return
        task.rate_limit_kbps = max(0, int(kbps or 0))
        if task_id in self._task_rate_buckets:
            self._task_rate_buckets[task_id].set_limit_kbps(task.rate_limit_kbps)
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task_id)

    def refresh_task_url(self, task_id: str, new_url: str, validate: bool = True) -> Tuple[bool, str]:
        task = self.tasks.get(task_id)
        if not task:
            return False, "Task not found"
        norm = normalize_url(new_url).strip()
        if not norm:
            return False, "Invalid URL"
        if task.status == TaskStatus.DOWNLOADING:
            self.pause_task(task_id)
            w = self._active_workers.get(task_id)
            if w and w.isRunning():
                w.wait(2000)
        if validate:
            proxy, trust_env = self._resolve_proxy(norm)
            headers = self._parse_custom_headers(task.custom_headers_json)
            probe = probe_url_head(
                norm,
                proxy=proxy if proxy else None,
                trust_env=trust_env,
                user_agent=self.config.settings.user_agent,
                custom_headers=headers,
            )
            if not probe.ok:
                return False, probe.error or "Failed to verify new URL"
            if task.total > 0 and probe.total > 0 and probe.total != task.total:
                return False, f"File size mismatch ({task.total} vs {probe.total} bytes)"
            task.final_url = probe.final_url or norm
            task.accept_ranges = probe.accept_ranges
        else:
            task.final_url = norm
        self._manual_run_ids.add(task_id)
        task.url = norm
        task.etag = ""
        task.last_modified = ""
        task.error_message = ""
        task.notified = False
        task.status = TaskStatus.QUEUED
        task.append_log("Refreshed download address; queued for resume")
        self._persist_task(task, force=True)
        self._wake_concurrency_timer()
        self.sig_task_updated.emit(task_id)
        return True, ""

    def start_queue(self):
        self.queue_running = True
        if not any(t.status in (TaskStatus.QUEUED, TaskStatus.DOWNLOADING) for t in self.tasks.values()):
            for t in list(self.tasks.values()):
                if t.status == TaskStatus.PAUSED:
                    self.resume_task(t.id, manual=False)
        self.sig_queue_state.emit(True)
        self._wake_concurrency_timer()
        self._tick()

    def stop_queue(self):
        self.queue_running = False
        self._manual_run_ids.clear()
        for t in list(self.tasks.values()):
            if t.status == TaskStatus.DOWNLOADING:
                self.pause_task(t.id)
        self.sig_queue_state.emit(False)

    def shutdown(self):
        self._concurrency_timer.stop()
        self._shutdown_reliability()
        for tid, ev in list(self._pause_events.items()):
            ev.set()
            t = self.tasks.get(tid)
            if t and t.status == TaskStatus.DOWNLOADING:
                t.status = TaskStatus.PAUSED
                t.speed = 0.0
                t.eta = None
                t.active_connections = 0
        for w in list(self._active_workers.values()):
            if w.isRunning():
                w.wait(3000)
        for tid in list(self._pending_file_deletes):
            self._flush_pending_deletes(tid)
        for t in self.tasks.values():
            self._persist_task(t, force=True)
        self.config.close()

    def _proxy_for_task(self, task: DownloadTask):
        return self._resolve_proxy(task.url)

    def _resolve_proxy(self, url: str = ""):
        s = self.config.settings
        rule = proxy_rule_for_url(s, url)
        if rule is not None:
            return rule
        if s.proxy_mode == "custom":
            url = sanitize_proxy_string(s.proxy_protocol, s.proxy_host, s.proxy_port, s.proxy_user, s.proxy_pass)
            if url:
                return url, False
            return None, True
        if s.proxy_mode == "browser":
            return get_proxy_from_browser(), True
        if s.proxy_mode == "none":
            return "", False
        return None, True

    @staticmethod
    def _parse_custom_headers(raw: str) -> Dict[str, str]:
        if not raw:
            return {}
        try:
            d = json.loads(raw)
            if not isinstance(d, dict):
                return {}
            return {str(k): str(v) for k, v in d.items() if not str(k).startswith("_caa_")}
        except Exception:
            return {}

    def _tick(self):
        now_m = time.monotonic()
        self._check_network_waits()
        self._check_stalled()
        finished_ids = []
        for k, w in list(self._active_workers.items()):
            reported = bool(getattr(w, "_caa_reported_outcome", False))
            p_ev = self._pause_events.get(k)
            c_ev = self._cancel_events.get(k)
            if w.isFinished():
                if reported or (p_ev is not None and p_ev.is_set()) or (c_ev is not None and c_ev.is_set()):
                    finished_ids.append(k)
                else:
                    first_fin = self._worker_finished_at.setdefault(k, now_m)
                    if (now_m - first_fin) >= 1.5:
                        finished_ids.append(k)
            elif not w.isRunning() and (now_m - self._worker_started_at.get(k, now_m)) > 5.0:
                finished_ids.append(k)
        for tid in finished_ids:
            w = self._active_workers.pop(tid, None)
            p_ev = self._pause_events.pop(tid, None)
            c_ev = self._cancel_events.pop(tid, None)
            self._worker_started_at.pop(tid, None)
            self._worker_finished_at.pop(tid, None)
            if w:
                w.deleteLater()
            if tid in self._pending_file_deletes:
                # Deferred so that file signals the worker queued before exiting are delivered first
                QtCore.QTimer.singleShot(0, lambda t=tid: self._flush_pending_deletes(t))
            tk = self.tasks.get(tid)
            reported = bool(getattr(w, "_caa_reported_outcome", False)) if w is not None else True
            if tk and not reported and tk.status == TaskStatus.DOWNLOADING:
                if c_ev is not None and c_ev.is_set():
                    tk.status = TaskStatus.CANCELED
                elif p_ev is not None and p_ev.is_set():
                    tk.status = TaskStatus.PAUSED
                else:
                    tk.status = TaskStatus.ERROR
                    tk.error_message = tk.error_message or "Download worker terminated unexpectedly"
                    tk.append_log(f"Error: {tk.error_message}")
                tk.speed = 0.0
                tk.eta = None
                tk.active_connections = 0
                self._manual_run_ids.discard(tid)
                self._persist_task(tk, force=True)
                self.sig_task_updated.emit(tid)

        limit = max(1, int(self.config.settings.concurrent_limit or 2))
        if self.queue_running and len(self._active_workers) < limit:
            for task in list(self.tasks.values()):
                if task.status == TaskStatus.QUEUED and task.id not in self._active_workers:
                    self._start_worker(task)
                    if len(self._active_workers) >= limit:
                        break
        elif self._manual_run_ids and len(self._active_workers) < limit:
            for tid in list(self._manual_run_ids):
                task = self.tasks.get(tid)
                if not task or task.status in (TaskStatus.COMPLETED, TaskStatus.PAUSED, TaskStatus.CANCELED, TaskStatus.ERROR):
                    self._manual_run_ids.discard(tid)
                    continue
                if task.status == TaskStatus.QUEUED and tid not in self._active_workers:
                    self._start_worker(task)
                    if len(self._active_workers) >= limit:
                        break

        has_work = bool(self._active_workers) or any(
            t.status in (TaskStatus.QUEUED, TaskStatus.DOWNLOADING) for t in self.tasks.values()
        )
        want_ms = 500 if has_work else 2000
        if self._concurrency_timer.isActive() and self._concurrency_timer.interval() != want_ms:
            self._concurrency_timer.setInterval(want_ms)

    def _start_worker(self, task: DownloadTask) -> bool:
        s = self.config.settings
        if self.is_waiting_for_network(task.id) or proxy_decision_pending(s, task.url):
            return False
        self._clear_offline_note(task)
        pause_ev = threading.Event()
        cancel_ev = threading.Event()
        self._pause_events[task.id] = pause_ev
        self._cancel_events[task.id] = cancel_ev

        try:
            proxy, trust_env = self._proxy_for_task(task)
            saved_segs = self.config.db.load_segments(task.id)
            limiter = CompositeRateLimiter(self.global_rate_bucket, self._get_task_bucket(task))
            conns = task.max_connections or s.max_connections
            headers = self._parse_custom_headers(task.custom_headers_json)

            worker = HttpSegmentedWorker(
                task_id=task.id,
                url=task.url,
                download_dir=task.save_dir or s.download_dir,
                pause_event=pause_ev,
                cancel_event=cancel_ev,
                proxy=proxy if proxy else None,
                trust_env=trust_env,
                user_agent=s.user_agent,
                custom_headers=headers,
                max_connections=conns,
                per_host_limit=s.per_host_limit,
                temp_dir=s.temp_dir,
                conflict_policy=s.conflict_policy,
                existing_temp_file=task.last_temp_file,
                existing_segments=saved_segs,
                expected_etag=task.etag,
                expected_last_modified=task.last_modified,
                expected_total=task.total,
                preferred_filename=str(self._task_meta(task).get("_caa_filename") or ""),
                rate_limiter=limiter,
                host_limiter=self.host_limiter,
                allow_media_fallback=False,
                on_segments_persist=self._persist_segments,
            )
        except Exception as exc:
            self._pause_events.pop(task.id, None)
            self._cancel_events.pop(task.id, None)
            self._manual_run_ids.discard(task.id)
            err_msg = f"{type(exc).__name__}: {exc}"[:300]
            task.status = TaskStatus.ERROR
            task.speed = 0.0
            task.eta = None
            task.active_connections = 0
            task.error_message = err_msg
            task.append_log(f"Worker startup failed: {err_msg}")
            log.exception("Failed to start worker for %s", task.id[:8])
            self._persist_task(task, force=True)
            self.sig_task_updated.emit(task.id)
            return False
        self._active_workers[task.id] = worker
        self._worker_started_at[task.id] = time.monotonic()

        def on_progress(tid, d):
            if getattr(worker, "_caa_superseded", False):
                return
            tk = self.tasks.get(tid)
            if not tk:
                return
            if "segments" in d and isinstance(d["segments"], list):
                tk.segments_snapshot = d["segments"]
            if "active_connections" in d:
                tk.active_connections = int(d.get("active_connections") or 0)
            if tk.status in (TaskStatus.PAUSED, TaskStatus.CANCELED):
                if d.get("status") == "paused":
                    tk.downloaded = int(d.get("downloaded") or tk.downloaded)
                    tk.total = int(d.get("total") or tk.total)
                    tk.progress_percent = d.get("percent") or tk.progress_percent
                    self._persist_task(tk, force=True)
                    self.sig_task_updated.emit(tid)
                return
            tk.status = TaskStatus.DOWNLOADING
            tk.downloaded = int(d.get("downloaded") or 0)
            tk.total = int(d.get("total") or 0)
            tk.speed = d.get("speed")
            tk.eta = d.get("eta")
            tk.progress_percent = d.get("percent") or 0.0
            self._persist_task(tk, force=False)
            self.sig_task_updated.emit(tid)

        def on_meta(tid, meta):
            tk = self.tasks.get(tid)
            if not tk:
                return
            if meta.get("title"):
                tk.title = meta["title"]
            if meta.get("mime_type"):
                tk.mime_type = str(meta["mime_type"] or "")
            if meta.get("final_url"):
                tk.final_url = str(meta["final_url"] or "")
            if meta.get("etag"):
                tk.etag = str(meta["etag"] or "")
            if meta.get("last_modified"):
                tk.last_modified = str(meta["last_modified"] or "")
            if "accept_ranges" in meta:
                tk.accept_ranges = bool(meta["accept_ranges"])
            self._persist_task(tk, force=True)
            self.sig_task_updated.emit(tid)

        def on_file(tid, path):
            if tid in self._pending_file_deletes:
                self._pending_file_deletes[tid].append(path)
                return
            tk = self.tasks.get(tid)
            if tk and path:
                tk.last_temp_file = path
                self._persist_task(tk, force=True)
                self.sig_task_updated.emit(tid)

        def on_done(tid, final_path):
            if tid in self._pending_file_deletes:
                self._pending_file_deletes[tid].append(final_path)
                return
            worker._caa_reported_outcome = True
            self._manual_run_ids.discard(tid)
            tk = self.tasks.get(tid)
            if not tk:
                return
            if final_path and self._html_page_received(tk, final_path):
                return
            tk.status = TaskStatus.COMPLETED
            tk.progress_percent = 100.0
            tk.speed = 0.0
            tk.eta = 0
            tk.active_connections = 0
            tk.segments_snapshot = []
            tk.filepath = final_path or tk.filepath
            if tk.filepath and not tk.title:
                tk.title = os.path.basename(tk.filepath)
            self.config.db.clear_segments(tid)
            tk.error_code = tk.error_message = ""
            self._mark_finished_file(tk)
            tk.append_log(f"Download completed: {os.path.basename(tk.filepath or '')}")
            self._persist_task(tk, force=True)
            self.sig_task_updated.emit(tid)
            self.config.add_history(HistoryEntry(
                id=tk.id, url=tk.url, title=tk.title, filepath=tk.filepath or "",
                status="success", timestamp=time.time(),
            ))

        def on_error(tid, msg, network_checked=False):
            if not network_checked and getattr(worker, "_caa_superseded", False):
                return
            worker._caa_reported_outcome = True
            self._manual_run_ids.discard(tid)
            tk = self.tasks.get(tid)
            if not tk:
                return
            if msg == "canceled" or cancel_ev.is_set():
                tk.status = TaskStatus.CANCELED
            elif pause_ev.is_set():
                tk.status = TaskStatus.PAUSED
            elif not network_checked and self._wait_for_network(tk, msg, lambda: on_error(tid, msg, True)):
                return
            else:
                tk.status = TaskStatus.ERROR
            tk.speed = 0.0
            tk.eta = None
            tk.active_connections = 0
            tk.error_message = (strip_ansi(msg).strip() or "Download failed") if tk.status == TaskStatus.ERROR else ""
            tk.append_log(f"Error: {tk.error_message[:200]}" if tk.status == TaskStatus.ERROR else tk.status)
            self._persist_task(tk, force=True)
            self.sig_task_updated.emit(tid)

        try:
            worker.sig_progress.connect(on_progress)
            worker.sig_meta.connect(on_meta)
            worker.sig_file.connect(on_file)
            worker.sig_done.connect(on_done)
            worker.sig_error.connect(on_error)
            task.status = TaskStatus.DOWNLOADING
            self._persist_task(task, force=True)
            self.sig_task_updated.emit(task.id)
            worker.start()
            return True
        except Exception as exc:
            self._active_workers.pop(task.id, None)
            self._pause_events.pop(task.id, None)
            self._cancel_events.pop(task.id, None)
            self._worker_started_at.pop(task.id, None)
            self._manual_run_ids.discard(task.id)
            task.status = TaskStatus.ERROR
            task.error_message = f"{type(exc).__name__}: {exc}"[:300]
            task.append_log(f"Worker launch failed: {task.error_message}")
            self._persist_task(task, force=True)
            self.sig_task_updated.emit(task.id)
            return False
