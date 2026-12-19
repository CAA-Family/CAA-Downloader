# -*- coding: utf-8 -*-
"""Isolated smoke & HTTP E2E test suite for CAA Downloader Lite."""

import hashlib
import http.server
import os
import socketserver
import sys
import tempfile
import threading
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
_ISO = tempfile.mkdtemp(prefix="caa_lite_test_")
os.environ["APPDATA"] = _ISO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6 import QtCore, QtWidgets

from caa_downloader.app import _handle_setup_flags, enable_crash_handler, main as _lite_main
from caa_downloader.core.models import TaskStatus
from caa_downloader.storage.config import ConfigManager
from caa_downloader.ui.dialogs.add_url import AddUrlDialog
from caa_downloader.ui.dialogs.download_info import DownloadInfoDialog
from caa_downloader.ui.dialogs.settings import SettingsDialog
from caa_downloader.ui.dialogs.startup import AboutDialog
from caa_downloader.ui.main_window import MainWindow
from caa_downloader.ui.theme import THEME_ORDER, apply_app_theme, current_theme_id

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
cfg = ConfigManager(base_dir=os.path.join(_ISO, "lite_cfg"))
cfg.settings.proxy_mode = "none"
apply_app_theme("frosted_daylight")
assert THEME_ORDER == ("frosted_daylight", "modern_carbon"), f"Unexpected themes: {THEME_ORDER}"

win = MainWindow(cfg, "en")
win.show()
app.processEvents()

# Test live switching between both base themes with Settings open
sd = SettingsDialog(cfg, win.tr, win)
sd.show()
app.processEvents()
assert len(sd._theme_cards) == 2
sd.select_theme("modern_carbon")
assert current_theme_id() == "modern_carbon"
sd.select_theme("frosted_daylight")
assert current_theme_id() == "frosted_daylight"
sd.accept()
sd.deleteLater()

# Test AddUrlDialog & AboutDialog
ad = AboutDialog(win.tr, win)
assert "GitHub" in ad._link_buttons
ad.close()
ad.deleteLater()

add_d = AddUrlDialog(cfg, win.tr, win, mgr=win.mgr)
add_d.reset_for_open("https://example.com/file.zip")
assert add_d.url() == "https://example.com/file.zip"
add_d.close()
add_d.deleteLater()

# Real multi-connection download from local HTTP server
srv_dir = tempfile.mkdtemp(prefix="caa_lite_srv_")
dl_dir = tempfile.mkdtemp(prefix="caa_lite_dl_")
payload = os.urandom(256 * 1024)
expected_sha = hashlib.sha256(payload).hexdigest()
with open(os.path.join(srv_dir, "sample.bin"), "wb") as f:
    f.write(payload)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=srv_dir, **kwargs)
    def log_message(self, *args, **kwargs):
        pass


class _ThreadingServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


with _ThreadingServer(("127.0.0.1", 0), _QuietHandler) as httpd:
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    info_d = None
    try:
        tid = win.mgr.add_task(f"http://127.0.0.1:{port}/sample.bin", save_dir=dl_dir)
        info_d = DownloadInfoDialog(win.mgr, tid, win.tr, win)
        info_d.show()
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            app.processEvents()
            if win.mgr.tasks[tid].status in (TaskStatus.COMPLETED, TaskStatus.ERROR):
                break
            time.sleep(0.05)
        t = win.mgr.tasks[tid]
        assert t.status == TaskStatus.COMPLETED, f"Expected COMPLETED, got {t.status}: {t.error_message}"
        assert os.path.isfile(t.filepath)
        with open(t.filepath, "rb") as f:
            got_sha = hashlib.sha256(f.read()).hexdigest()
        assert got_sha == expected_sha, "SHA-256 mismatch!"
    finally:
        if info_d is not None:
            info_d.close()
            info_d.deleteLater()
        win.close()
        win.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()
        httpd.shutdown()
assert callable(_lite_main) and callable(enable_crash_handler)
assert _handle_setup_flags(["--setup-install", "--lang=fa"]) == 0
print("LITE SMOKE & HTTP E2E TEST: ALL PASSED")
