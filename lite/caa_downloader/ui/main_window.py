# -*- coding: utf-8 -*-
"""MainWindow for CAA Downloader Lite (single Main Queue, 2 themes, browser extension RPC)."""

import os
import shutil
import threading
import time
import weakref
from typing import Dict, List, Optional, Set

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import (
    APP_NAME,
    APP_VERSION,
    COL_ACTIONS_W,
    COL_ETA_W,
    COL_SIZE_W,
    COL_SPEED_W,
    FILE_CATEGORIES,
)
from caa_downloader.core.manager import DownloadManager
from caa_downloader.core.models import DownloadTask, TaskStatus
from caa_downloader.core.url_router import classify_file_category
from caa_downloader.i18n import Translations
from caa_downloader.integrations.rpc_server import LocalRpcServer
from caa_downloader.paths import ensure_dir, find_resource
from caa_downloader.storage.config import ConfigManager
from caa_downloader.storage.logger import get_logger
from caa_downloader.ui.dialogs.add_url import AddUrlDialog
from caa_downloader.ui.dialogs.download_info import DownloadInfoDialog
from caa_downloader.ui.dialogs.settings import SettingsDialog
from caa_downloader.ui.dialogs.startup import AboutDialog
from caa_downloader.ui.icons import line_icon, make_labeled_tool_button, refresh_tool_button, tabular_font
from caa_downloader.ui.theme import apply_app_theme, current_tokens
from caa_downloader.ui.widgets.progress import Sparkline
from caa_downloader.ui.widgets.sidebar import SideItem
from caa_downloader.ui.widgets.task_row import TaskWidget
from caa_downloader.utils import format_bytes, format_speed, looks_like_url, normalize_url, reveal_in_explorer

log = get_logger("ui.main_window")


class MainWindow(QtWidgets.QMainWindow):
    _sig_disk_space_ready = QtCore.Signal(str)

    def __init__(self, cfg: ConfigManager, lang: str):
        super().__init__()
        self.cfg = cfg
        self.tr = Translations(lang)
        self.mgr = DownloadManager(cfg)
        self._task_widgets: Dict[str, TaskWidget] = {}
        self._last_status: Dict[str, str] = {}
        self._selected_id: Optional[str] = None
        self._selected_ids: Set[str] = set()
        self._filter_key = "all"
        self._closing = False
        self._last_disk_probe_ts = 0.0
        self._disk_probe_busy = False

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1100, 700)
        self.setMinimumSize(860, 560)
        self.apply_icon()
        self._setup_tray()
        self._build_ui()
        self._setup_shortcuts()
        self._setup_rpc()
        self._load_existing()

    def apply_icon(self):
        p = find_resource("icon.ico")
        icon = QtGui.QIcon(p) if p else self.style().standardIcon(QtWidgets.QStyle.SP_ComputerIcon)
        self.setWindowIcon(icon)

    def _setup_tray(self):
        self.tray = QtWidgets.QSystemTrayIcon(self.windowIcon(), self)
        menu = QtWidgets.QMenu()
        menu.addAction(self.tr.tr("Show"), self._restore_window)
        menu.addAction(self.tr.tr("Add URL"), self.open_add_dialog)
        menu.addSeparator()
        menu.addAction(self.tr.tr("Quit"), self._quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._restore_window() if r == QtWidgets.QSystemTrayIcon.DoubleClick else None)
        self.tray.show()

    def _restore_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self):
        self._closing = True
        self.rpc_server.stop()
        self.mgr.shutdown()
        QtWidgets.QApplication.quit()

    def _build_ui(self):
        tr = self.tr.tr
        central = QtWidgets.QWidget()
        central.setObjectName("Page")
        self.setCentralWidget(central)
        outer = QtWidgets.QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Top toolbar
        topbar = QtWidgets.QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(74)
        tl = QtWidgets.QHBoxLayout(topbar)
        tl.setContentsMargins(16, 8, 16, 8)
        tl.setSpacing(8)

        self.btn_add = QtWidgets.QPushButton(f"  + {tr('Add URL')}")
        self.btn_add.setObjectName("AddBtn")
        self.btn_add.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_add.clicked.connect(self.open_add_dialog)
        tl.addWidget(self.btn_add)

        vsep = QtWidgets.QFrame()
        vsep.setObjectName("VSep")
        vsep.setFixedHeight(32)
        tl.addWidget(vsep)

        self._tool_buttons = []
        for ic, lbl, tip, cb, col in (
            ("play", tr("Resume"), tr("Resume selected"), self._resume_selected, "#10B981"),
            ("pause", tr("Stop"), tr("Pause selected"), self._pause_selected, "#F59E0B"),
            ("stop-all", tr("Stop All"), tr("Pause all downloads"), self.mgr.pause_all, "#FB7185"),
            ("trash", tr("Delete"), tr("Delete selected"), self._delete_selected, "#EF4444"),
            ("clear-done", tr("Clear Done"), tr("Delete completed"), self.mgr.clear_completed, None),
            ("gear", tr("Settings"), tr("Settings"), self.open_settings, None),
            ("info", tr("About"), tr("About"), self._open_about, None),
        ):
            b = make_labeled_tool_button(ic, lbl, tip, color=col)
            b.clicked.connect(cb)
            self._tool_buttons.append(b)
            tl.addWidget(b)

        tl.addStretch()
        self.le_search = QtWidgets.QLineEdit()
        self.le_search.setObjectName("SearchBox")
        self.le_search.setPlaceholderText(tr("Search downloads..."))
        self.le_search.setClearButtonEnabled(True)
        self.le_search.textChanged.connect(self._refresh_views)
        tl.addWidget(self.le_search)
        outer.addWidget(topbar)

        # Body: Sidebar + List
        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        side = QtWidgets.QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        sv = QtWidgets.QVBoxLayout(side)
        sv.setContentsMargins(10, 10, 10, 10)
        sv.setSpacing(2)

        self._side_group = QtWidgets.QButtonGroup(self)
        self._side_group.setExclusive(True)
        self._side_items: Dict[str, SideItem] = {}

        def _add_head(text):
            lb = QtWidgets.QLabel(text.upper())
            lb.setObjectName("SideHeading")
            sv.addWidget(lb)

        def _add_side(key, ic, label, col):
            it = SideItem(key, ic, label, True, icon_color=col)
            self._side_group.addButton(it)
            self._side_items[key] = it
            it.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            sv.addWidget(it)

        _add_head(tr("Downloads"))
        _add_side("all", "all", tr("All"), "#38BDF8")
        _add_side("downloading", "download", tr("Downloading"), "#3B82F6")
        _add_side("completed", "check", tr("Completed"), "#10B981")
        _add_side("stopped", "pause", tr("Stopped"), "#F59E0B")
        _add_side("errors", "alert", tr("Errors"), "#EF4444")

        _add_head(tr("Categories"))
        _add_side("video", "video", tr("Video"), "#A78BFA")
        _add_side("compressed", "zip", tr("Compressed"), "#FBBF24")
        _add_side("software", "app", tr("Software"), "#2DD4BF")
        _add_side("documents", "doc", tr("Documents"), "#60A5FA")

        _add_head(tr("Queues"))
        _add_side("main_queue", "queue", tr("Main Queue"), "#0D9488")
        sv.addStretch()
        self._side_items["all"].setChecked(True)

        body.addWidget(side)
        vsep2 = QtWidgets.QFrame()
        vsep2.setObjectName("VSep")
        body.addWidget(vsep2)

        # Main list area
        main_col = QtWidgets.QVBoxLayout()
        main_col.setContentsMargins(16, 12, 16, 10)
        main_col.setSpacing(8)

        hdr = QtWidgets.QFrame()
        hdr.setObjectName("ListHeader")
        hdr.setFixedHeight(36)
        hl = QtWidgets.QHBoxLayout(hdr)
        hl.setContentsMargins(14, 0, 14, 0)
        hl.setSpacing(12)
        hl.addSpacing(42)
        for text, stretch, fixed_w, align in (
            (tr("Name"), 5, 0, QtCore.Qt.AlignLeft),
            (tr("Progress"), 3, 0, QtCore.Qt.AlignRight),
            (tr("Speed"), 0, COL_SPEED_W, QtCore.Qt.AlignRight),
            (tr("Time Left"), 0, COL_ETA_W, QtCore.Qt.AlignRight),
            (tr("Size"), 0, COL_SIZE_W, QtCore.Qt.AlignRight),
            ("", 0, COL_ACTIONS_W, QtCore.Qt.AlignRight),
        ):
            lb = QtWidgets.QLabel(text)
            lb.setObjectName("ColHeader")
            lb.setAlignment(align | QtCore.Qt.AlignVCenter)
            if fixed_w:
                lb.setFixedWidth(fixed_w)
            hl.addWidget(lb, stretch)
        main_col.addWidget(hdr)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        list_w = QtWidgets.QWidget()
        list_w.setObjectName("ScrollContent")
        self.vlist = QtWidgets.QVBoxLayout(list_w)
        self.vlist.setContentsMargins(0, 0, 4, 0)
        self.vlist.setSpacing(8)

        self.empty_box = QtWidgets.QLabel(tr("No downloads yet — click + Add URL to start."))
        self.empty_box.setObjectName("MetaLabel")
        self.empty_box.setAlignment(QtCore.Qt.AlignCenter)
        self.empty_box.setMinimumHeight(140)
        self.vlist.addWidget(self.empty_box)
        self.vlist.addStretch()
        scroll.setWidget(list_w)
        main_col.addWidget(scroll, 1)
        body.addLayout(main_col, 1)
        outer.addLayout(body, 1)

        # Status bar
        sb = QtWidgets.QFrame()
        sb.setObjectName("StatusBar")
        sb.setFixedHeight(34)
        sl = QtWidgets.QHBoxLayout(sb)
        sl.setContentsMargins(16, 0, 16, 0)
        sl.setSpacing(14)
        self.lbl_speed = QtWidgets.QLabel("0 B/s")
        self.lbl_speed.setObjectName("StatusSpeed")
        tabular_font(self.lbl_speed)
        self.lbl_active = QtWidgets.QLabel(f"{tr('Active')}: 0")
        self.lbl_active.setObjectName("StatusItem")
        self.lbl_disk = QtWidgets.QLabel("")
        self.lbl_disk.setObjectName("StatusItem")
        self.spark = Sparkline()
        sl.addWidget(self.lbl_speed)
        sl.addWidget(self.lbl_active)
        sl.addWidget(self.lbl_disk)
        sl.addStretch()
        sl.addWidget(self.spark)
        outer.addWidget(sb)

        self.add_dlg = AddUrlDialog(self.cfg, self.tr, self, mgr=self.mgr)
        self.mgr.sig_task_added.connect(self.on_task_added)
        self.mgr.sig_task_updated.connect(self.on_task_updated)
        self.mgr.sig_task_removed.connect(self.on_task_removed)
        self._sig_disk_space_ready.connect(self._on_disk_space_ready)

        self._status_timer = QtCore.QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._refresh_status_bar)
        self._status_timer.start()
        self._refresh_status_bar()

    def _setup_shortcuts(self):
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+N"), self, activated=self.open_add_dialog)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+F"), self, activated=self.le_search.setFocus)
        QtGui.QShortcut(QtGui.QKeySequence("Delete"), self, activated=self._delete_selected)

    def _setup_rpc(self):
        self.rpc_server = LocalRpcServer(
            port=self.cfg.settings.rpc_port,
            token=self.cfg.settings.rpc_token,
            parent=self,
            config_provider=lambda: {
                "exception_domains": list(self.cfg.settings.browser_exception_domains or []),
            },
        )
        self.rpc_server.sig_download_request.connect(self._on_rpc_request)
        if self.cfg.settings.rpc_enabled:
            self.rpc_server.start(self.cfg.settings.rpc_port, self.cfg.settings.rpc_token)

    def _on_rpc_request(self, req: dict):
        url = str(req.get("url") or "").strip()
        if not url or not looks_like_url(url):
            return
        headers = {}
        for src, dst in (("referer", "Referer"), ("cookies", "Cookie"), ("user_agent", "User-Agent")):
            if req.get(src):
                headers[dst] = str(req[src])
        if req.get("silent") or self.cfg.settings.rpc_silent_start:
            self.mgr.add_task(url, custom_headers=headers or None, title=str(req.get("filename") or ""))
        else:
            self._restore_window()
            self.open_add_dialog(url, referer=headers.get("Referer", ""), extra_headers=headers, filename=str(req.get("filename") or ""))

    def _load_existing(self):
        for tid in list(self.mgr.tasks.keys()):
            self.on_task_added(tid)
        self._refresh_views()

    def _set_filter(self, key: str):
        self._filter_key = key
        self._refresh_views()

    def _task_matches(self, t: DownloadTask) -> bool:
        k = self._filter_key
        S = TaskStatus
        if k == "downloading":
            ok = t.status == S.DOWNLOADING
        elif k == "completed":
            ok = t.status == S.COMPLETED
        elif k == "stopped":
            ok = t.status in (S.PAUSED, S.CANCELED)
        elif k == "errors":
            ok = t.status == S.ERROR
        elif k == "main_queue":
            ok = t.status in (S.QUEUED, S.DOWNLOADING, S.PAUSED)
        elif k in FILE_CATEGORIES:
            ok = classify_file_category(path=t.filepath or t.last_temp_file, title=t.title, url=t.url, mime=t.mime_type) == k
        else:
            ok = True
        q = self.le_search.text().strip().lower()
        if ok and q and q not in (t.title or "").lower() and q not in (t.url or "").lower():
            ok = False
        return ok

    def _refresh_views(self):
        S = TaskStatus
        counts = {k: 0 for k in self._side_items}
        counts["all"] = len(self.mgr.tasks)
        visible = 0
        for tid, t in self.mgr.tasks.items():
            if t.status == S.DOWNLOADING:
                counts["downloading"] += 1
            elif t.status == S.COMPLETED:
                counts["completed"] += 1
            elif t.status in (S.PAUSED, S.CANCELED):
                counts["stopped"] += 1
            elif t.status == S.ERROR:
                counts["errors"] += 1
            if t.status in (S.QUEUED, S.DOWNLOADING, S.PAUSED):
                counts["main_queue"] += 1
            cat = classify_file_category(path=t.filepath or t.last_temp_file, title=t.title, url=t.url, mime=t.mime_type)
            if cat in counts:
                counts[cat] += 1
            tw = self._task_widgets.get(tid)
            if tw:
                show = self._task_matches(t)
                tw.setVisible(show)
                visible += 1 if show else 0
        for k, it in self._side_items.items():
            it.set_count(counts.get(k, 0))
        self.empty_box.setVisible(visible == 0)

    def _select_task(self, tid: str, modifiers):
        mods = QtCore.Qt.KeyboardModifiers(modifiers)
        if mods & QtCore.Qt.ControlModifier:
            if tid in self._selected_ids:
                self._selected_ids.discard(tid)
            else:
                self._selected_ids.add(tid)
        else:
            self._selected_ids = {tid}
        self._selected_id = tid if tid in self._selected_ids else next(iter(self._selected_ids), None)
        for k, tw in self._task_widgets.items():
            tw.set_selected(k in self._selected_ids)

    def _resume_selected(self):
        for tid in list(self._selected_ids):
            self.mgr.resume_task(tid)

    def _pause_selected(self):
        for tid in list(self._selected_ids):
            self.mgr.pause_task(tid)

    def _delete_selected(self):
        for tid in list(self._selected_ids):
            self.mgr.remove_task(tid, delete_file=False)

    def open_add_dialog(self, initial_url: str = "", *, referer: str = "", extra_headers=None, filename: str = ""):
        if not initial_url:
            clip = QtWidgets.QApplication.clipboard().text().strip()
            initial_url = clip if (clip and looks_like_url(clip) and "\n" not in clip) else ""
        self.add_dlg.reset_for_open(initial_url, referer=referer, extra_headers=extra_headers, filename=filename)
        if self.add_dlg.exec():
            u = self.add_dlg.url()
            if looks_like_url(u):
                probed = self.add_dlg.probed_info()
                rate = self.add_dlg.spin_rate.value()
                self.mgr.add_task(
                    u,
                    rate_limit_kbps=rate if rate > 0 else None,
                    save_dir=self.add_dlg.save_dir(),
                    title=(filename or (probed.filename if probed else "")),
                    total=(probed.total if probed else 0),
                    custom_headers=self.add_dlg.custom_headers() or None,
                    paused=not self.add_dlg.start_immediately,
                )

    def open_task_info(self, tid: str):
        dlg = DownloadInfoDialog(self.mgr, tid, self.tr, self)
        dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        dlg.show()

    def open_settings(self):
        prev_lang = self.cfg.settings.language
        dlg = SettingsDialog(self.cfg, self.tr, self)
        try:
            accepted = bool(dlg.exec())
            lang_changed = bool(dlg._lang_changed)
        finally:
            dlg.deleteLater()
        if accepted:
            apply_app_theme(self.cfg.settings.theme)
            self.mgr.set_global_rate_limit(self.cfg.settings.global_rate_limit_kbps)
            if self.cfg.settings.rpc_enabled:
                self.rpc_server.start(self.cfg.settings.rpc_port, self.cfg.settings.rpc_token)
            else:
                self.rpc_server.stop()
            if lang_changed and self.cfg.settings.language != prev_lang:
                QtWidgets.QMessageBox.information(self, self.tr.tr("Language"), self.tr.tr("Language changes after restart."))

    def _open_about(self):
        dlg = AboutDialog(self.tr, self)
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()

    def _refresh_theme_widgets(self):
        for b in self._tool_buttons:
            refresh_tool_button(b)
        for it in self._side_items.values():
            it.refresh_theme()
        for tw in self._task_widgets.values():
            tw.refresh_theme()

    def _on_disk_space_ready(self, text: str):
        self._disk_probe_busy = False
        self.lbl_disk.setText(text)

    def _schedule_disk_probe(self, active: int):
        now = time.monotonic()
        if self._disk_probe_busy or (self._last_disk_probe_ts > 0 and now - self._last_disk_probe_ts < (15.0 if active else 60.0)):
            return
        self._disk_probe_busy = True
        self._last_disk_probe_ts = now
        dl_dir = self.cfg.settings.download_dir
        prefix = self.tr.tr("Free space")
        ref = weakref.ref(self)

        def _work():
            try:
                target = dl_dir if os.path.isdir(dl_dir) else os.path.expanduser("~")
                txt = f"{prefix}: {format_bytes(shutil.disk_usage(target).free)}"
            except Exception:
                txt = ""
            w = ref()
            if w is not None and not w._closing:
                try:
                    w._sig_disk_space_ready.emit(txt)
                except RuntimeError:
                    pass

        threading.Thread(target=_work, daemon=True).start()

    def _refresh_status_bar(self):
        active = [t for t in self.mgr.tasks.values() if t.status == TaskStatus.DOWNLOADING]
        total = sum(float(t.speed or 0.0) for t in active)
        self.lbl_speed.setText(format_speed(total))
        self.lbl_active.setText(f"{self.tr.tr('Active')}: {len(active)}")
        self.spark.push(total)
        self._schedule_disk_probe(len(active))
        want_ms = 1000 if (active or not self.spark.is_idle_flat()) else 5000
        if self._status_timer.interval() != want_ms:
            self._status_timer.setInterval(want_ms)

    def on_task_added(self, tid: str):
        task = self.mgr.tasks.get(tid)
        if not task or tid in self._task_widgets:
            return
        tw = TaskWidget(task, self.tr)
        tw.sig_pause.connect(self.mgr.pause_task)
        tw.sig_resume.connect(self.mgr.resume_task)
        tw.sig_delete.connect(self.mgr.remove_task)
        tw.sig_open_folder.connect(self.open_task_folder)
        tw.sig_open_file.connect(self.open_task_file)
        tw.sig_clicked.connect(self._select_task)
        tw.sig_info.connect(self.open_task_info)
        tw.sig_refresh_url.connect(self._refresh_task_url)
        self.vlist.insertWidget(self.vlist.count() - 1, tw)
        self._task_widgets[tid] = tw
        self._last_status[tid] = task.status
        self._refresh_views()

    def on_task_updated(self, tid: str):
        task = self.mgr.tasks.get(tid)
        if not task:
            return
        tw = self._task_widgets.get(tid)
        if tw:
            tw.update_task(task)
        if self._last_status.get(tid) != task.status:
            self._last_status[tid] = task.status
            self._refresh_views()

    def on_task_removed(self, tid: str):
        tw = self._task_widgets.pop(tid, None)
        self._last_status.pop(tid, None)
        self._selected_ids.discard(tid)
        if tw:
            tw.setParent(None)
            tw.deleteLater()
        self._refresh_views()

    def open_task_folder(self, tid: str):
        task = self.mgr.tasks.get(tid)
        if not task:
            return
        p = task.filepath or task.last_temp_file or task.save_dir or self.cfg.settings.download_dir
        if not reveal_in_explorer(p):
            folder = p if os.path.isdir(p) else os.path.dirname(p)
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder or self.cfg.settings.download_dir))

    def open_task_file(self, tid: str):
        task = self.mgr.tasks.get(tid)
        if task and task.filepath and os.path.exists(task.filepath):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(task.filepath))

    def _refresh_task_url(self, tid: str):
        task = self.mgr.tasks.get(tid)
        if not task:
            return
        new_url, ok = QtWidgets.QInputDialog.getText(
            self, self.tr.tr("Refresh Download Address"), self.tr.tr("Enter the new download link for this file:"), text=task.url
        )
        if ok and new_url.strip() and looks_like_url(new_url.strip()):
            self.mgr.refresh_task_url(tid, new_url.strip(), validate=True)

    def closeEvent(self, e):
        self._closing = True
        self.rpc_server.stop()
        self.mgr.shutdown()
        super().closeEvent(e)
