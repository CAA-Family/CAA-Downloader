# -*- coding: utf-8 -*-
"""Regression tests: removing a running download with its files, and resuming right after Cancel."""

import http.server
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import time
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
_ISO = tempfile.mkdtemp(prefix="caa_lite_cancel_")
os.environ["APPDATA"] = _ISO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6 import QtWidgets

from caa_downloader.core.manager import DownloadManager
from caa_downloader.core.models import TaskStatus
from caa_downloader.storage.config import ConfigManager

BODY = os.urandom(1024) * 4096  # 4 MB


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    delay = 0.03

    def handle_error(self, request, client_address):
        pass


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, send_body):
        a, b, rng = 0, len(BODY) - 1, self.headers.get("Range")
        if rng:
            x, y = rng[6:].split("-")
            a, b = int(x), min(b, int(y)) if y else b
        self.send_response(206 if rng else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", '"v1"')
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(b - a + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(BODY)}")
        self.end_headers()
        for pos in range(a, b + 1, 65536) if send_body else ():
            self.wfile.write(BODY[pos:min(pos + 65536, b + 1)])
            time.sleep(self.server.delay)

    def do_GET(self):
        self._reply(True)

    def do_HEAD(self):
        self._reply(False)


def mgr_headers(mgr, task):
    return mgr._parse_custom_headers(task.custom_headers_json)


class TestCancelAndRemove(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def pump(self, cond, timeout=20.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        return False

    def begin(self, connections=4):
        srv = _Server(("127.0.0.1", 0), _Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        sub = tempfile.mkdtemp(dir=_ISO)
        cfg = ConfigManager(base_dir=sub)
        cfg.settings.download_dir = self.dl = os.path.join(sub, "dl")
        os.makedirs(self.dl)
        cfg.settings.proxy_mode = "none"
        cfg.settings.max_connections = connections
        mgr = DownloadManager(cfg)
        self.addCleanup(mgr.shutdown)
        tid = mgr.add_task(f"http://127.0.0.1:{srv.server_address[1]}/f.bin", immediate=True)
        return srv, mgr, tid

    def begin_partial(self, connections=4):
        srv, mgr, tid = self.begin(connections)
        self.assertTrue(self.pump(lambda: mgr.tasks[tid].downloaded > len(BODY) // 5))
        return srv, mgr, tid

    def assert_files_after_stop(self, mgr, expected):
        self.assertTrue(self.pump(lambda: not mgr._active_workers))
        self.pump(lambda: os.listdir(self.dl) == [], 0.5)
        self.assertEqual(os.listdir(self.dl), expected)

    def test_remove_running_download_deletes_part_file(self):
        for connections in (4, 1):
            with self.subTest(connections=connections):
                _srv, mgr, tid = self.begin_partial(connections)
                mgr.remove_task(tid, delete_file=True)
                self.assertNotIn(tid, mgr.tasks)
                self.assert_files_after_stop(mgr, [])

    def test_remove_before_part_file_was_reported(self):
        _srv, mgr, tid = self.begin()
        self.assertTrue(self.pump(lambda: tid in mgr._active_workers))
        while not os.listdir(self.dl):  # no event processing: the file signal stays queued
            time.sleep(0.01)
        mgr.remove_task(tid, delete_file=True)
        self.assert_files_after_stop(mgr, [])

    def test_remove_then_exit_deletes_part_file(self):
        _srv, mgr, tid = self.begin_partial()
        mgr.remove_task(tid, delete_file=True)
        mgr.shutdown()
        self.assertEqual(os.listdir(self.dl), [])

    def test_batch_cookies_stay_with_their_own_link(self):
        from caa_downloader.ui.main_window import MainWindow
        cfg = ConfigManager(base_dir=tempfile.mkdtemp(dir=_ISO))
        cfg.settings.rpc_enabled = False
        win = MainWindow(cfg, "en")
        self.addCleanup(win.close)
        win._on_rpc_batch_request({"referer": "http://127.0.0.1/", "items": [
            {"url": "http://127.0.0.1:9/a.zip", "cookies": "sid=A"}, {"url": "http://localhost:9/b.zip", "cookies": ""}]})
        got = [mgr_headers(win.mgr, t) for t in win.mgr.tasks.values()]
        self.assertEqual(got, [{"Referer": "http://127.0.0.1/", "Cookie": "sid=A"}, {"Referer": "http://127.0.0.1/"}])

    def test_unreadable_config_is_kept(self):
        base = tempfile.mkdtemp(dir=_ISO)
        with open(os.path.join(base, "config.json"), "w", encoding="utf-8") as f:
            f.write("{broken")
        cfg = ConfigManager(base_dir=base)
        self.addCleanup(cfg.db.close)
        cfg.save()
        kept = [n for n in os.listdir(base) if n.startswith("config.json.corrupt-")]
        self.assertEqual(len(kept), 1)
        with open(os.path.join(base, kept[0]), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{broken")

    def test_remove_keeps_files_unless_asked(self):
        _srv, mgr, tid = self.begin_partial()
        mgr.remove_task(tid, delete_file=False)
        self.assert_files_after_stop(mgr, ["f.bin.part"])

    def test_remove_keeps_file_used_by_another_task(self):
        _srv, mgr, tid = self.begin_partial()
        other = mgr.add_task("http://127.0.0.1:9/other.bin", paused=True)
        mgr.tasks[other].last_temp_file = mgr.tasks[tid].last_temp_file
        mgr.remove_task(tid, delete_file=True)
        self.assert_files_after_stop(mgr, ["f.bin.part"])

    def test_resume_right_after_cancel(self):
        for connections in (4, 1):
            with self.subTest(connections=connections):
                srv, mgr, tid = self.begin_partial(connections)
                mgr.cancel_task(tid)
                mgr.resume_task(tid)
                self.assertTrue(self.pump(lambda: mgr.tasks[tid].status == TaskStatus.DOWNLOADING, 8))
                srv.delay = 0.0
                self.assertTrue(self.pump(lambda: mgr.tasks[tid].status == TaskStatus.COMPLETED))
                self.assertEqual(os.listdir(self.dl), ["f.bin"])
                with open(mgr.tasks[tid].filepath, "rb") as f:
                    self.assertTrue(f.read() == BODY)

    def test_cancel_resume_cancel_stays_canceled(self):
        _srv, mgr, tid = self.begin_partial()
        mgr.cancel_task(tid)
        mgr.resume_task(tid)
        mgr.cancel_task(tid)
        self.assertTrue(self.pump(lambda: not mgr._active_workers))
        self.pump(lambda: False, 1.2)
        self.assertEqual(mgr.tasks[tid].status, TaskStatus.CANCELED)


def tearDownModule():
    shutil.rmtree(_ISO, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
