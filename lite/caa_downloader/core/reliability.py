# -*- coding: utf-8 -*-
"""Behaviour shared by the download managers: waiting for the network, stalled downloads, moving files, undo, finishing."""

import copy
import json
import os
import shutil
import threading
import time
import urllib.request
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from PySide6 import QtCore

from caa_downloader.core.error_help import is_html_instead_of_file, is_network_error
from caa_downloader.core.models import EngineType, TaskStatus
from caa_downloader.core.net_rules import can_reach, host_of, is_loopback_host, os_reports_offline
from caa_downloader.integrations.file_marks import apply_server_time, mark_of_the_web
from caa_downloader.storage.logger import get_logger
from caa_downloader.utils import sanitize_filename, unique_filepath

log = get_logger("core.reliability")

HTML_PAGE_ERROR = "The server sent a web page instead of the file"
STALLED_ERROR = "Download stalled: no data received"
WAITING_ERROR = "Waiting for the network"


class _Bridge(QtCore.QObject):
    """Delivers results of plain threads to the manager's thread."""
    sig_probe = QtCore.Signal(str, int, bool)       # task_id, wait generation, reachable
    sig_moved = QtCore.Signal(str, str, str)        # task_id, new path, error


class ReliabilityMixin:
    NET_RECHECK_SEC = 15.0
    NET_WAIT_MAX_SEC = 24 * 3600.0
    STALL_MAX_RECONNECTS = 3
    UNDO_LIMIT = 200

    def _init_reliability(self):
        self._net_wait: Dict[str, dict] = {}
        self._net_generation = 0
        self._stall_watch: Dict[str, dict] = {}
        self._removed: "OrderedDict[str, tuple]" = OrderedDict()
        self._moving: Dict[str, threading.Thread] = {}
        self._bridge = _Bridge()
        self._bridge.sig_probe.connect(self._on_net_probe)
        self._bridge.sig_moved.connect(self._on_file_moved)

    # ---------- Per-task options kept next to the HTTP headers ----------

    def _set_task_meta(self, task, key: str, value) -> None:
        try:
            meta = json.loads(task.custom_headers_json) if task.custom_headers_json else {}
        except ValueError:
            meta = {}
        meta = meta if isinstance(meta, dict) else {}
        if value in (None, ""):
            meta.pop(key, None)
        else:
            meta[key] = value
        task.custom_headers_json = json.dumps(meta, ensure_ascii=False) if meta else ""

    def _task_meta(self, task) -> dict:
        try:
            meta = json.loads(task.custom_headers_json) if task.custom_headers_json else {}
            return meta if isinstance(meta, dict) else {}
        except ValueError:
            return {}

    # ---------- Network outage: wait instead of failing (does not use up automatic retries) ----------

    def _network_endpoint(self, task) -> Tuple[str, int, bool]:
        """(host, port, is_proxy) that has to answer before this download can continue."""
        url = task.final_url or task.url
        proxy, trust_env = self._proxy_for_task(task)
        if proxy is None and trust_env:
            try:
                scheme = urlsplit(url).scheme.lower()
                if not urllib.request.proxy_bypass(host_of(url)):
                    proxy = urllib.request.getproxies().get(scheme) or ""
            except Exception:
                proxy = ""
        for cand, is_proxy in ((proxy, True), (url, False)):
            if not cand:
                continue
            try:
                sp = urlsplit(cand if "://" in cand else "http://" + cand)
                default = {"https": 443, "socks5": 1080}.get(sp.scheme.lower(), 8080 if is_proxy else 80)
                if sp.hostname:
                    return sp.hostname, sp.port or default, is_proxy
            except ValueError:
                pass
        return "", 0, False

    def _wait_for_network(self, task, message: str, on_reachable) -> bool:
        """
        Keep an interrupted download waiting when its server (or proxy) cannot be reached at all.
        `on_reachable` runs instead if the server answers, i.e. when the error has another reason.
        """
        if not self.config.settings.wait_for_network or not is_network_error(message):
            return False
        if task.downloaded <= 0 and not os_reports_offline():
            return False  # never connected: more likely a wrong address than an outage
        host, port, is_proxy = self._network_endpoint(task)
        if not host or (is_loopback_host(host) and not is_proxy):
            return False
        self._net_generation += 1
        self._net_wait[task.id] = {
            "host": host, "port": port, "since": time.monotonic(), "next": 0.0, "gen": self._net_generation,
            "message": message, "on_reachable": on_reachable, "confirmed": False, "busy": False, "proxy": is_proxy,
        }
        task.status = TaskStatus.QUEUED
        task.speed, task.eta, task.active_connections = 0.0, None, 0
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task.id)
        self._wake_concurrency_timer()
        self._check_network_waits()
        return True

    @staticmethod
    def _clear_offline_note(task):
        """A download that waited for the network when the application was closed starts normally."""
        if task.error_code == "offline":
            task.error_code = task.error_message = ""

    def is_waiting_for_network(self, task_id: str) -> bool:
        return task_id in self._net_wait

    def _check_network_waits(self):
        now = time.monotonic()
        for tid, w in list(self._net_wait.items()):
            task = self.tasks.get(tid)
            if task is None or task.status != TaskStatus.QUEUED:
                self._net_wait.pop(tid, None)  # paused, canceled, removed or restarted by the user
                continue
            if w["busy"] or now < w["next"]:
                continue
            w["busy"] = True

            def probe(tid=tid, gen=w["gen"], host=w["host"], port=w["port"], is_proxy=w["proxy"]):
                ok = self._probe_endpoint(host, port, is_proxy)
                try:
                    self._bridge.sig_probe.emit(tid, gen, ok)
                except RuntimeError:
                    pass  # the application is closing

            threading.Thread(target=probe, daemon=True, name="CAA-NetProbe").start()

    @staticmethod
    def _probe_endpoint(host: str, port: int, is_proxy: bool) -> bool:
        if not is_proxy:
            return can_reach(host, port)
        # A local proxy / VPN client that is not running refuses connections: that is an outage as well
        import socket
        try:
            socket.create_connection((host, port), timeout=4.0).close()
            return True
        except OSError:
            return False

    def _on_net_probe(self, task_id: str, generation: int, reachable: bool):
        w = self._net_wait.get(task_id)
        task = self.tasks.get(task_id)
        if w is None or w["gen"] != generation:
            return
        w["busy"], w["next"] = False, time.monotonic() + self.NET_RECHECK_SEC
        if task is None or task.status != TaskStatus.QUEUED:
            self._net_wait.pop(task_id, None)
            return
        if reachable:
            self._net_wait.pop(task_id, None)
            if w["confirmed"]:
                task.append_log("The network is back; continuing")
                task.error_code = task.error_message = ""
                self._persist_task(task, force=True)
                self.sig_task_updated.emit(task_id)
                self._wake_concurrency_timer()
            else:
                w["on_reachable"]()
            return
        if not w["confirmed"]:
            w["confirmed"] = True
            task.error_code, task.error_message = "offline", WAITING_ERROR
            task.append_log(f"{'The proxy' if w['proxy'] else 'The network'} is not reachable; "
                            "the download continues by itself when it is back")
            self._persist_task(task, force=True)
            self.sig_task_updated.emit(task_id)
            self.sig_network_waiting.emit(task_id)
        elif time.monotonic() - w["since"] > self.NET_WAIT_MAX_SEC:
            self._net_wait.pop(task_id, None)
            w["on_reachable"]()

    # ---------- Stalled or very slow downloads ----------

    def _check_stalled(self):
        s = self.config.settings
        limit = int(s.stall_timeout_sec or 0)
        now = time.monotonic()
        for tid in [t for t in self._stall_watch if t not in self._active_workers]:
            if self.tasks.get(tid) is None or self.tasks[tid].status not in (TaskStatus.QUEUED, TaskStatus.DOWNLOADING):
                self._stall_watch.pop(tid, None)
        if limit <= 0:
            return
        slow_bps = max(0, int(s.slow_speed_kbps or 0)) * 1024
        for tid, worker in list(self._active_workers.items()):
            task = self.tasks.get(tid)
            # Only downloads that can continue from where they are; a reconnect would restart the others from zero
            if (task is None or task.status != TaskStatus.DOWNLOADING or task.engine != EngineType.DIRECT
                    or not task.accept_ranges or task.downloaded <= 0 or getattr(worker, "_caa_superseded", False)):
                continue
            w = self._stall_watch.setdefault(tid, {"bytes": task.downloaded, "time": now, "tries": 0})
            gained = task.downloaded - w["bytes"]
            elapsed = now - w["time"]
            if elapsed < limit:
                if gained > 0 and not slow_bps:
                    w.update(bytes=task.downloaded, time=now, tries=0)
                continue
            too_slow = bool(slow_bps) and not self._is_speed_limited(task) and gained < slow_bps * elapsed
            if gained > 0 and not too_slow:
                w.update(bytes=task.downloaded, time=now, tries=0)
                continue
            w.update(bytes=task.downloaded, time=now, tries=w["tries"] + 1)
            if w["tries"] > self.STALL_MAX_RECONNECTS:
                self._stall_watch.pop(tid, None)
                if gained > 0:
                    continue  # slow but alive: keep it rather than fail it
                worker._caa_superseded = True
                self._pause_events[tid].set()
                self._fail_stalled(task)
            else:
                task.append_log(f"No progress for {int(elapsed)}s; reconnecting ({w['tries']}/{self.STALL_MAX_RECONNECTS})")
                self.reconnect_task(tid)

    def _is_speed_limited(self, task) -> bool:
        return bool(task.rate_limit_kbps or self.global_rate_bucket.limit_kbps)

    def _fail_stalled(self, task):
        task.status = TaskStatus.ERROR
        task.error_code, task.error_message = "stalled", STALLED_ERROR
        task.speed, task.eta, task.active_connections = 0.0, None, 0
        task.append_log(f"Error: {STALLED_ERROR}")
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task.id)

    def reconnect_task(self, task_id: str) -> bool:
        """Drop the current connections and continue from the saved bytes with new ones."""
        worker, task = self._active_workers.get(task_id), self.tasks.get(task_id)
        if worker is None or task is None or task.status != TaskStatus.DOWNLOADING:
            return False
        worker._caa_superseded = True
        self._pause_events[task_id].set()
        self._manual_run_ids.add(task_id)
        task.status = TaskStatus.QUEUED
        task.speed, task.eta, task.active_connections = 0.0, None, 0
        self._persist_task(task, force=True)
        self._wake_concurrency_timer()
        self.sig_task_updated.emit(task_id)
        return True

    def set_task_connections(self, task_id: str, count: int):
        """0 = use the general setting. A running, resumable download reconnects with the new number."""
        task = self.tasks.get(task_id)
        count = max(0, min(32, int(count or 0)))
        if task is None or task.max_connections == count:
            return
        task.max_connections = count
        self._persist_task(task, force=True)
        # Saved segments keep their boundaries; the engine splits them further for additional connections
        if task.engine == EngineType.DIRECT and task.accept_ranges:
            self.reconnect_task(task_id)
        self.sig_task_updated.emit(task_id)

    # ---------- Rename / move, find again ----------

    def relocate_task(self, task_id: str, new_dir: str = "", new_name: str = "") -> Tuple[bool, str]:
        """
        Rename and / or move a download. A finished file moves now (in the background to another drive);
        an unfinished direct download keeps its .part file and gets the new place when it finishes.
        """
        task = self.tasks.get(task_id)
        if task is None:
            return False, "Task not found"
        if task_id in self._moving:
            return False, "The file is being moved"
        new_dir = os.path.abspath(new_dir) if (new_dir or "").strip() else ""
        name = sanitize_filename(new_name, fallback="") if (new_name or "").strip() else ""
        if new_dir:
            try:
                os.makedirs(new_dir, exist_ok=True)
            except OSError as e:
                return False, str(e)

        if task.status == TaskStatus.COMPLETED:
            src = task.filepath
            if not src or not os.path.isfile(src):
                return False, "File not found"
            if name and not os.path.splitext(name)[1]:
                name += os.path.splitext(src)[1]
            dst = os.path.join(new_dir or os.path.dirname(src), name or os.path.basename(src))
            if os.path.abspath(dst) == os.path.abspath(src):
                return True, ""
            same_file = os.path.normcase(os.path.abspath(dst)) == os.path.normcase(os.path.abspath(src))
            if os.path.exists(dst) and not same_file:
                return False, "A file with this name already exists"
            try:
                os.rename(src, dst)  # same drive: instant
            except FileExistsError:
                return False, "A file with this name already exists"
            except OSError as e:
                if os.path.splitdrive(os.path.abspath(src))[0].lower() == os.path.splitdrive(dst)[0].lower() \
                        and os.name == "nt":
                    return False, str(e)
                self._move_in_background(task_id, src, dst)
                return True, ""
            self._set_file_place(task, dst)
            return True, ""

        if task.engine not in ("", EngineType.DIRECT):
            return False, "Only direct downloads can be changed before they finish"
        if new_dir:
            task.save_dir = new_dir
        if name:
            if not os.path.splitext(name)[1]:
                name += os.path.splitext(task.title or "")[1]
            self._set_task_meta(task, "_caa_filename", name)
            task.title = name
        worker = self._active_workers.get(task_id)
        if worker is not None and hasattr(worker, "set_destination"):
            worker.set_destination(new_dir, name)
        task.append_log("New destination saved; the file goes there when it finishes")
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task_id)
        return True, ""

    def _set_file_place(self, task, path: str):
        task.filepath = path
        task.save_dir = os.path.dirname(path)
        task.title = os.path.basename(path)
        task.last_temp_file = "" if not os.path.exists(task.last_temp_file or "") else task.last_temp_file
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task.id)

    def _move_in_background(self, task_id: str, src: str, dst: str):
        def run():
            err = ""
            tmp = dst + ".moving"
            try:
                shutil.copy2(src, tmp)
                if os.path.exists(dst):
                    raise FileExistsError("A file with this name already exists")
                os.rename(tmp, dst)
                os.remove(src)
            except OSError as e:
                err = str(e)
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            try:
                self._bridge.sig_moved.emit(task_id, "" if err else dst, err)
            except RuntimeError:
                pass

        th = threading.Thread(target=run, daemon=False, name="CAA-Move")
        self._moving[task_id] = th
        th.start()

    def _on_file_moved(self, task_id: str, path: str, error: str):
        self._moving.pop(task_id, None)
        task = self.tasks.get(task_id)
        if task is not None and path:
            task.append_log("File moved")
            self._set_file_place(task, path)
        elif task is not None:
            task.append_log(f"Could not move the file: {error}")
        self.sig_file_moved.emit(task_id, not error, error)

    def relink_file(self, task_id: str, path: str) -> bool:
        """Point a finished download at the place its file was moved to outside the application."""
        task = self.tasks.get(task_id)
        if task is None or not os.path.isfile(path):
            return False
        self._set_file_place(task, os.path.abspath(path))
        return True

    def find_moved_file(self, task_id: str, *, time_limit: float = 3.0) -> str:
        """Look for a missing finished file by name and size near its old place and in the download folder."""
        task = self.tasks.get(task_id)
        if task is None or not task.filepath:
            return ""
        name, size = os.path.normcase(os.path.basename(task.filepath)), task.total or task.downloaded
        old_dir = os.path.dirname(task.filepath)
        roots = [old_dir, os.path.dirname(old_dir), self.config.settings.download_dir]
        end, seen = time.monotonic() + time_limit, set()
        for root in roots:
            if not os.path.isdir(root) or os.path.dirname(os.path.abspath(root)) == os.path.abspath(root):
                continue  # never scan a whole drive
            base_depth = os.path.abspath(root).count(os.sep)
            for folder, dirs, files in os.walk(root):
                if time.monotonic() > end:
                    return ""
                key = os.path.normcase(os.path.abspath(folder))
                if key in seen or os.path.abspath(folder).count(os.sep) - base_depth >= 3:
                    dirs[:] = []
                if key in seen:
                    continue
                seen.add(key)
                for fn in files:
                    if os.path.normcase(fn) == name:
                        cand = os.path.join(folder, fn)
                        try:
                            if not size or os.path.getsize(cand) == size:
                                return cand
                        except OSError:
                            pass
        return ""

    # ---------- Undo "remove from list" ----------

    def _remember_removed(self, task, delete_file: bool):
        self._net_wait.pop(task.id, None)
        self._stall_watch.pop(task.id, None)
        if delete_file:
            self._removed.pop(task.id, None)
            return
        self._removed[task.id] = (copy.copy(task), list(self.config.db.load_segments(task.id) or []))
        while len(self._removed) > self.UNDO_LIMIT:
            self._removed.popitem(last=False)

    def _segments_of_removed(self, task_id: str, segments: List[dict]) -> bool:
        """A removed download that is still stopping reports its last position here instead of to the database."""
        snap = self._removed.get(task_id)
        if snap is None:
            return False
        self._removed[task_id] = (snap[0], list(segments))
        return True

    def undo_remove(self, task_ids: List[str]) -> int:
        """Put tasks removed in this session back on the list; unfinished ones come back paused."""
        restored = 0
        for tid in task_ids:
            if tid not in self._removed or tid in self.tasks:
                continue
            old = self._active_workers.get(tid)
            if old is not None:
                old._caa_superseded = True  # still exiting after the removal; its result no longer counts
                old.wait(3000)  # it saves its last segments into the snapshot (see _persist_segments)
            task, segments = self._removed.pop(tid)
            if task.status in (TaskStatus.DOWNLOADING, TaskStatus.QUEUED, TaskStatus.CANCELED) and not task.filepath:
                task.status = TaskStatus.PAUSED
            task.speed, task.eta, task.active_connections = 0.0, None, 0
            task.notified = True if task.status in (TaskStatus.COMPLETED, TaskStatus.ERROR) else False
            task.segments_snapshot = segments
            self.tasks[tid] = task
            self._persist_task(task, force=True)
            if segments:
                self._persist_segments(tid, segments)
            self.sig_task_added.emit(tid)
            restored += 1
        return restored

    # ---------- After the last byte ----------

    def _html_page_received(self, task, path: str) -> bool:
        """Turn a saved login / error page into a clear error and free the file name for the next try."""
        if (not self.config.settings.detect_html_pages or task.engine != EngineType.DIRECT
                or not is_html_instead_of_file(path)):
            return False
        kept = unique_filepath(os.path.dirname(path), os.path.basename(path) + ".html")
        try:
            os.replace(path, kept)
            task.append_log(f"The received page was kept as {os.path.basename(kept)}")
        except OSError as e:
            log.warning("Could not rename the received page: %s", e)
        task.status = TaskStatus.ERROR
        task.error_code, task.error_message = "html_page", HTML_PAGE_ERROR
        task.filepath = task.last_temp_file = task.etag = task.last_modified = ""
        task.downloaded = task.total = 0
        task.progress_percent, task.speed, task.eta, task.active_connections = 0.0, 0.0, None, 0
        task.segments_snapshot = []
        self.config.db.clear_segments(task.id)
        task.append_log(f"Error: {HTML_PAGE_ERROR}")
        self._persist_task(task, force=True)
        self.sig_task_updated.emit(task.id)
        return True

    def _mark_finished_file(self, task):
        s = self.config.settings
        if not task.filepath or not os.path.isfile(task.filepath):
            return
        # The mark is written first: adding it would change the modification date again
        if s.mark_of_the_web and task.url.lower().startswith(("http://", "https://")):
            mark_of_the_web(task.filepath, task.final_url or task.url)
        if s.file_time_source == "server" and task.last_modified:
            apply_server_time(task.filepath, task.last_modified)

    def _shutdown_reliability(self):
        self._net_wait.clear()
        for th in list(self._moving.values()):
            th.join()  # an interrupted move could leave two copies


def remember_recent_dir(settings, path: str, limit: int = 8) -> None:
    """Most recently used download folders first, without duplicates."""
    path = os.path.abspath(path) if (path or "").strip() else ""
    if not path:
        return
    old = [p for p in (settings.recent_dirs or []) if isinstance(p, str)]
    settings.recent_dirs = ([path] + [p for p in old if os.path.normcase(p) != os.path.normcase(path)])[:limit]


def existing_file(task) -> Optional[str]:
    return task.filepath if task.filepath and os.path.isfile(task.filepath) else None
