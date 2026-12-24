# -*- coding: utf-8 -*-
"""Behaviour shared with the Full edition, checked inside the Lite application."""

import os
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_cancel_remove as common  # noqa: E402  (isolates APPDATA; starts the test server)
from test_cancel_remove import BODY, ROOT, TaskStatus  # noqa: E402

from PySide6 import QtWidgets  # noqa: E402

from caa_downloader.core import net_rules  # noqa: E402
from caa_downloader.integrations import cli  # noqa: E402


class TestManagerFeatures(common.TestCancelAndRemove):
    # The inherited tests run in their own file
    for _name in [n for n in dir(common.TestCancelAndRemove) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def finish(self, srv, mgr, tid):
        srv.delay = 0.0
        self.assertTrue(self.pump(lambda: mgr.tasks[tid].status == TaskStatus.COMPLETED), mgr.tasks[tid].error_message)

    def test_rename_while_downloading(self):
        srv, mgr, tid = self.begin_partial()
        self.assertEqual(mgr.relocate_task(tid, os.path.join(self.dl, "sub"), "new.bin"), (True, ""))
        self.finish(srv, mgr, tid)
        self.assertEqual(mgr.tasks[tid].filepath, os.path.join(self.dl, "sub", "new.bin"))
        self.assertEqual(os.path.getsize(mgr.tasks[tid].filepath), len(BODY))
        if sys.platform == "win32":
            self.assertTrue(os.path.exists(mgr.tasks[tid].filepath + ":Zone.Identifier"))

    def test_undo_continues_the_download(self):
        srv, mgr, tid = self.begin_partial()
        mgr.remove_task(tid)
        self.assertEqual(mgr.undo_remove([tid]), 1)
        self.assertEqual(mgr.tasks[tid].status, TaskStatus.PAUSED)
        mgr.resume_task(tid)
        self.finish(srv, mgr, tid)
        with open(mgr.tasks[tid].filepath, "rb") as f:
            self.assertTrue(f.read() == BODY)

    def test_connections_change_live(self):
        srv, mgr, tid = self.begin_partial(4)
        mgr.set_task_connections(tid, 2)
        self.assertTrue(self.pump(lambda: mgr.tasks[tid].status == TaskStatus.DOWNLOADING, 8))
        self.finish(srv, mgr, tid)
        self.assertEqual(mgr.tasks[tid].max_connections, 2)

    def test_outage_waits_and_continues(self):
        srv, mgr, tid = self.begin_partial()
        mgr.NET_RECHECK_SEC = 0.2
        reachable = [False]
        mgr._probe_endpoint = lambda *_a: reachable[0]
        mgr._network_endpoint = lambda _t: ("example.test", 80, False)
        worker = mgr._active_workers[tid]
        mgr._pause_events[tid].set()
        self.assertTrue(self.pump(lambda: worker.isFinished()))
        self.pump(lambda: False, 0.8)
        task = mgr.tasks[tid]
        task.status = TaskStatus.DOWNLOADING
        self.assertTrue(mgr._wait_for_network(task, "ConnectError: All connection attempts failed", lambda: None))
        self.assertTrue(self.pump(lambda: task.error_code == "offline", 5))
        self.pump(lambda: False, 1.0)
        self.assertEqual(task.status, TaskStatus.QUEUED)
        reachable[0] = True
        self.finish(srv, mgr, tid)
        self.assertEqual(task.error_code, "")

    def test_no_proxy_list(self):
        _srv, mgr, _tid = self.begin()
        s = mgr.config.settings
        s.proxy_mode, s.proxy_host, s.proxy_port, s.no_proxy_hosts = "custom", "127.0.0.1", "9", ["*.ir"]
        self.assertEqual(mgr._resolve_proxy("https://dl.site.ir/x"), ("", False))
        self.assertEqual(mgr._resolve_proxy("https://site.com/x"), ("http://127.0.0.1:9", False))

    def test_html_instead_of_a_file(self):
        _srv, mgr, tid = self.begin()
        with patch.object(common, "BODY", b"<!DOCTYPE html><html>sign in</html>"):
            self.pump(lambda: mgr.tasks[tid].status in (TaskStatus.COMPLETED, TaskStatus.ERROR))
        self.assertEqual(mgr.tasks[tid].error_code, "html_page")


class TestWindowFeatures(unittest.TestCase):
    pump = common.TestCancelAndRemove.pump

    def setUp(self):
        import tempfile
        from caa_downloader.ui.main_window import MainWindow
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cfg = common.ConfigManager(base_dir=tempfile.mkdtemp(dir=common._ISO))
        cfg.settings.rpc_enabled = cfg.settings.notify = False
        self.win = MainWindow(cfg, "en")
        self.addCleanup(self.win.close)

    def test_row_menu_undo_and_links(self):
        win = self.win
        a = win.mgr.add_task("http://127.0.0.1:9/a.bin", paused=True)
        win._selected_ids = {a}
        win.copy_selected_links()
        self.assertEqual(QtWidgets.QApplication.clipboard().text(), "http://127.0.0.1:9/a.bin")
        win._delete_selected()
        self.assertFalse(win.mgr.tasks or win._undo_bar.isHidden())
        win._undo_bar.button.click()
        self.assertIn(a, win._task_widgets)

    def test_error_is_explained(self):
        win = self.win
        a = win.mgr.add_task("http://127.0.0.1:9/a.bin", paused=True)
        t = win.mgr.tasks[a]
        t.status, t.error_message = TaskStatus.ERROR, "HTTP 403 Forbidden"
        win.on_task_updated(a)
        self.assertIn("refused", win._task_widgets[a].lbl_sub.text())

    def test_settings_pages(self):
        from caa_downloader.ui.dialogs.settings import SettingsDialog
        dlg = SettingsDialog(self.win.cfg, self.win.tr, self.win)
        self.addCleanup(dlg.deleteLater)
        dlg._advanced._switches["wait_for_network"].setChecked(False)
        dlg._proxy_rules.te_no_proxy.setPlainText("*.ir")
        dlg.accept()
        s = self.win.cfg.settings
        self.assertEqual((s.wait_for_network, s.no_proxy_hosts), (False, ["*.ir"]))

    def test_details_dialog(self):
        from caa_downloader.ui.dialogs.download_info import DownloadInfoDialog
        a = self.win.mgr.add_task("http://127.0.0.1:9/a.bin", paused=True)
        dlg = DownloadInfoDialog(self.win.mgr, a, self.win.tr, self.win)
        self.addCleanup(dlg.deleteLater)
        dlg.spin_connections.setValue(3)
        dlg.spin_connections.editingFinished.emit()
        self.assertEqual(self.win.mgr.tasks[a].max_connections, 3)

    def test_command_line_in_the_running_application(self):
        from caa_downloader import app as app_mod
        key = f"caa_lite_test_{os.getpid()}"
        srv = app_mod._SingleInstanceServer(self.win, key)
        self.assertTrue(srv.start())
        self.addCleanup(srv.close)
        links = [x for i in range(60) for x in ("--add", f"http://127.0.0.1:9/{i}-{'x' * 90}.zip")]
        req, err = cli.parse_cli(links + ["--paused", "--connections", "2"])
        self.assertEqual(err, "")
        self.assertTrue(app_mod._notify_existing_instance(cli.encode_request(req), key))
        self.assertTrue(self.pump(lambda: len(self.win.mgr.tasks) == 60, 10))

    def test_x_hides_the_window_and_exit_ends_the_program(self):
        win = self.win
        with patch.object(QtWidgets.QSystemTrayIcon, "isSystemTrayAvailable", return_value=True),                 patch.object(win._tray, "isVisible", return_value=True):
            win.keep_in_tray = True
            win.show()
            tid = win.mgr.add_task("http://127.0.0.1:9/x.bin", paused=True)
            win.open_task_info(tid)
            info = win._open_info_dialogs[tid]
            self.assertIsNone(info.parent())
            self.assertFalse(win.close())
            self.assertFalse(win.isVisible() or win._closing)
            self.assertTrue(info.isVisible())
            with patch.object(QtWidgets.QApplication, "quit"):
                win.quit_application()
            self.assertTrue(win._closing)

    def test_browser_link_opens_only_its_own_window(self):
        from caa_downloader.ui.dialogs.add_url import AddUrlDialog
        for visible in (False, True):
            self.win.setVisible(visible)
            self.win._recent_rpc_ts.clear()
            self.win._on_rpc_request({"url": "http://127.0.0.1:9/a.zip", "filename": "a.zip"})
            dlg = next(d for d in self.win._standalone_dialogs if isinstance(d, AddUrlDialog))
            self.assertIsNone(dlg.parent())
            self.assertFalse(dlg.isModal())
            self.assertEqual(self.win.isVisible(), visible)
            dlg.reject()
            self.assertFalse(self.win._standalone_dialogs)

    def test_link_picker_for_several_links(self):
        from caa_downloader.ui.dialogs import link_picker
        items = [{"url": f"http://127.0.0.1:9/{n}", "filename": n} for n in ("a.zip", "b.zip", "c.zip")]
        shown = []

        def choose(dlg, take):
            shown.append(len(dlg.items))
            dlg.selected_items = lambda: dlg.items[:take]
            return 1 if take else 0

        for take, count in ((2, 2), (0, 2)):
            self.win._on_rpc_batch({"items": items})
            dlg = next(d for d in self.win._standalone_dialogs if isinstance(d, link_picker.LinkPickerDialog))
            self.assertIsNone(dlg.parent())
            self.assertFalse(self.win.isVisible())
            dlg.accept() if choose(dlg, take) else dlg.reject()
            self.assertEqual(len(self.win.mgr.tasks), count)
        self.win._on_rpc_batch({"items": items[2:]})  # one link: no question
        self.assertEqual((shown, len(self.win.mgr.tasks)), ([3, 3], 3))

    def test_search_filters(self):
        win = self.win
        a = win.mgr.add_task("http://one.test/a.zip", paused=True)
        b = win.mgr.add_task("http://two.test/b.pdf", paused=True)
        t = win.mgr.tasks[b]
        t.status, t.error_message = TaskStatus.ERROR, "x"
        for text, want in (("site:one.test", {a}), ("status:error", {b}), ("ext:pdf two", {b}), ("", {a, b}), ("size:>1gb", set())):
            win.le_search.setText(text)
            self.assertEqual({i for i, x in win.mgr.tasks.items() if win._task_matches(x)}, want, text)
        from caa_downloader.ui.search_filters import build_filter_menu
        menu = build_filter_menu(win.le_search, win.tr.tr, (), win.frequent_sites())
        self.addCleanup(menu.deleteLater)
        self.assertGreater(len(menu.actions()), 3)

    def test_high_contrast_and_names(self):
        from caa_downloader.ui import accessibility as acc, theme as T
        from caa_downloader.ui.dialogs.settings import SettingsDialog
        self.addCleanup(lambda: (acc.set_high_contrast(False), T.apply_app_theme("frosted_daylight", force=True)))
        for high, ratio in ((False, 4.5), (True, 7.0)):
            acc.set_high_contrast(high)
            for tid in T.THEME_ORDER:
                t = T.compose_tokens(tid)
                for key in ("text", "muted"):
                    self.assertGreaterEqual(acc.contrast_of(t, key, "bg"), ratio - 0.01, (tid, key, high))
        acc.set_high_contrast(False)
        dlg = SettingsDialog(self.win.cfg, self.win.tr, self.win)
        self.addCleanup(dlg.deleteLater)
        acc.AccessibilityHelper.prepare(dlg)
        self.assertTrue(dlg.le_host.accessibleName())
        dlg._advanced._switches["high_contrast"].setChecked(True)
        dlg.accept()
        self.assertTrue(self.win.cfg.settings.high_contrast and acc.high_contrast())

    def test_update_without_a_key_only_opens_the_page(self):
        from caa_downloader.constants import UPDATE_EDITION
        from caa_downloader.tools import signed_update
        from caa_downloader.tools.updater import UpdateInfo
        from caa_downloader.ui import update_flow
        self.assertEqual(UPDATE_EDITION, "lite")
        self.assertFalse(signed_update.supported())
        info = UpdateInfo(ok=True, update_available=True, latest_version="99.0.0", release_url="https://x/",
                          assets={"update.json": "a", "update.json.sig": "b"})
        opened = []
        with patch.object(QtWidgets.QMessageBox, "question", lambda *a: QtWidgets.QMessageBox.Yes), \
                patch.object(update_flow.QtGui.QDesktopServices, "openUrl", lambda u: opened.append(u.toString())), \
                patch.object(self.win, "install_version", lambda *a: self.fail("installed")):
            self.win._on_update_info(info, True)
        self.assertEqual(opened, ["https://x/"])

    def test_wrong_command_line(self):
        r = subprocess.run([sys.executable, "-c", "import sys; from caa_downloader.app import main; sys.exit(main())",
                            "--add", "nonsense"], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
