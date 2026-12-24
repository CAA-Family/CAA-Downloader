# -*- coding: utf-8 -*-
"""Actions on downloads that both main windows share: drag and drop, undo, warnings, extra menu entries."""

import os
from collections import Counter
from typing import Callable, List

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import APP_NAME, APP_VERSION
from caa_downloader.core.error_help import build_error_report, explain_error
from caa_downloader.core.models import EngineType, TaskStatus
from caa_downloader.core.net_rules import host_of
from caa_downloader.ui.dialogs.task_tools import ConnectionDoctorDialog, ConnectionsSpin, RelocateDialog
from caa_downloader.storage.logger import set_logging_enabled
from caa_downloader.ui.theme import current_tokens
from caa_downloader.ui.widgets.progress import set_reduce_motion

TASK_IDS_MIME = "application/x-caa-task-ids"


# Functions (task, tr) -> [(text, action, enabled)] that add entries to every download menu
MENU_PROVIDERS: list = []


class _Hub(QtCore.QObject):
    """Carries menu choices of any row widget to the main window."""
    sig_action = QtCore.Signal(str, str)    # action, task id
    can_cancel = staticmethod(lambda _task_id: False)  # the main window tells which failed downloads try again


hub = _Hub()


def add_extra_actions(menu: QtWidgets.QMenu, task, tr: Callable[[str], str]) -> None:
    """Menu entries every list view offers in addition to its own."""
    def add(text, action, enabled=True):
        act = menu.addAction(text)
        act.setEnabled(enabled)
        act.triggered.connect(lambda _=False: hub.sig_action.emit(action, task.id))

    menu.addSeparator()
    done = task.status == TaskStatus.COMPLETED
    direct = task.engine in ("", EngineType.DIRECT)
    if done and task.filepath and not os.path.exists(task.filepath):
        add(tr("Find Moved File..."), "find")
    else:
        add(tr("Rename or Move..."), "relocate", bool(task.filepath) if done else direct)
    if not done and direct:
        add(tr("Connections..."), "connections")
    for provider in MENU_PROVIDERS:
        for entry in provider(task, tr):
            add(*entry)
    add(tr("Copy Selected Links"), "copy_links")
    if task.status == TaskStatus.ERROR:
        if hub.can_cancel(task.id):
            add(tr("Stop Trying Again"), "cancel")
        add(tr("Copy Error Report"), "report")


def make_drag_mime(tasks) -> QtCore.QMimeData:
    """Finished files can be dropped into other programs; the ids let our own window move tasks."""
    mime = QtCore.QMimeData()
    urls = [QtCore.QUrl.fromLocalFile(t.filepath) for t in tasks
            if t.status == TaskStatus.COMPLETED and t.filepath and os.path.exists(t.filepath)]
    if urls:
        mime.setUrls(urls)
    mime.setData(TASK_IDS_MIME, "\n".join(t.id for t in tasks).encode("ascii"))
    return mime


def dragged_task_ids(mime: QtCore.QMimeData) -> List[str]:
    if not mime.hasFormat(TASK_IDS_MIME):
        return []
    return [x for x in bytes(mime.data(TASK_IDS_MIME)).decode("ascii", "ignore").splitlines() if x]


class RowMouseFilter(QtCore.QObject):
    """Starts drags and applies the double-click setting for a row widget or for a table's viewport."""

    def __init__(self, window, widget: QtWidgets.QWidget, id_at: Callable[[QtCore.QPoint], str]):
        super().__init__(widget)
        self._window, self._id_at = window, id_at
        self._press = None
        widget.installEventFilter(self)

    def eventFilter(self, obj, e):
        kind = e.type()
        if kind == QtCore.QEvent.MouseButtonPress and e.button() == QtCore.Qt.LeftButton:
            self._press = e.position().toPoint()
        elif kind == QtCore.QEvent.MouseButtonRelease:
            self._press = None
        elif kind == QtCore.QEvent.MouseMove and self._press is not None and e.buttons() & QtCore.Qt.LeftButton:
            if (e.position().toPoint() - self._press).manhattanLength() >= QtWidgets.QApplication.startDragDistance():
                tid, self._press = self._id_at(self._press), None
                if tid:
                    self._window.start_task_drag(tid, obj)
            return True
        elif kind == QtCore.QEvent.MouseButtonDblClick and e.button() == QtCore.Qt.LeftButton:
            tid = self._id_at(e.position().toPoint())
            return bool(tid) and self._window.run_double_click(tid)
        return False


class UndoBar(QtWidgets.QFrame):
    """A line at the bottom of the window that offers to take back the last removal."""
    VISIBLE_MS = 8000

    def __init__(self, window, tr, on_undo: Callable[[List[str]], None]):
        super().__init__(window)
        self._tr, self._on_undo = tr, on_undo
        self._ids: List[str] = []
        self.setObjectName("Card")
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(16, 8, 8, 8)
        h.setSpacing(14)
        self.label = QtWidgets.QLabel()
        self.button = QtWidgets.QPushButton(tr.tr("Undo"))
        self.button.setProperty("class", "primary")
        self.button.clicked.connect(self._undo)
        h.addWidget(self.label)
        h.addWidget(self.button)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.VISIBLE_MS)
        self._timer.timeout.connect(self._expire)
        window.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, e):
        if e.type() == QtCore.QEvent.Resize and not self.isHidden():
            self.place()
        return False

    def add(self, task_id: str):
        if not self._timer.isActive():
            self._ids.clear()
        self._ids.append(task_id)
        self.label.setText(f"{self._tr.tr('Removed from the list')}: {len(self._ids)}")
        t = current_tokens()
        self.setStyleSheet(f"#Card {{ background:{t['menu_bg'] if 'menu_bg' in t else t['preview_card']}; "
                           f"border:1px solid {t['border_solid']}; border-radius:10px; }}")
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self._timer.start()

    def place(self):
        p = self.parentWidget()
        self.move(max(0, (p.width() - self.width()) // 2), max(0, p.height() - self.height() - 48))

    def _expire(self):
        self._ids.clear()
        self.hide()

    def _undo(self):
        ids, self._ids = list(self._ids), []
        self._timer.stop()
        self.hide()
        self._on_undo(ids)


class TaskExtrasMixin:
    """Needs `cfg`, `tr`, `mgr`, `rpc_server`, `open_task_file`, `open_task_folder` and `open_task_info`."""

    def _init_task_extras(self):
        self.apply_extra_settings()
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Shift+C"), self, activated=self.copy_selected_links)
        self._undo_bar = UndoBar(self, self.tr, self._undo_removed)
        hub.sig_action.connect(self._on_task_extra_action)
        hub.can_cancel = self.mgr.is_retry_pending
        self.mgr.sig_network_waiting.connect(self._on_network_waiting)
        self.mgr.sig_file_moved.connect(self._on_task_file_moved)

    def apply_extra_settings(self):
        set_reduce_motion(self.cfg.settings.reduce_motion)
        set_logging_enabled(self.cfg.settings.logging_enabled)

    # ---------- Removing ----------

    def remove_task_with_undo(self, task_id: str, delete_file: bool = False):
        self.mgr.remove_task(task_id, delete_file)
        if not delete_file:
            self._undo_bar.add(task_id)

    def _undo_removed(self, ids: List[str]):
        self.mgr.undo_remove(ids)

    # ---------- Pausing ----------

    def pause_task_checked(self, task_id: str):
        """Pausing a download whose server cannot resume loses everything: ask first."""
        if self.confirm_pause([task_id]):
            self.mgr.pause_task(task_id)

    def confirm_pause(self, task_ids, parent=None) -> bool:
        lost = [t for t in (self.mgr.tasks.get(i) for i in task_ids) if t is not None
                and t.status == TaskStatus.DOWNLOADING and t.engine == EngineType.DIRECT
                and not t.accept_ranges and t.downloaded > 0]
        if not lost:
            return True
        tr = self.tr.tr
        box = QtWidgets.QMessageBox(parent or self)
        box.setIcon(QtWidgets.QMessageBox.Warning)
        box.setWindowTitle(tr("Pause"))
        box.setText(tr("This server does not support resuming. If you pause, the download starts again from zero."))
        if len(lost) > 1:
            box.setInformativeText("\n".join((t.title or t.url)[:80] for t in lost[:6]))
        pause = box.addButton(tr("Pause Anyway"), QtWidgets.QMessageBox.DestructiveRole)
        box.addButton(tr("Continue Downloading"), QtWidgets.QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is pause

    # ---------- Mouse ----------

    def run_double_click(self, task_id: str) -> bool:
        action = self.cfg.settings.double_click_action
        task = self.mgr.tasks.get(task_id)
        if action not in ("file", "folder", "details") or task is None:
            return False
        if action == "file" and task.filepath and os.path.exists(task.filepath):
            self.open_task_file(task_id)
        elif action == "folder":
            self.open_task_folder(task_id)
        else:
            self.open_task_info(task_id)
        return True

    def start_task_drag(self, task_id: str, source: QtWidgets.QWidget):
        ids = [i for i in self._selected_ids] if task_id in self._selected_ids else [task_id]
        tasks = [self.mgr.tasks[i] for i in ids if i in self.mgr.tasks]
        if not tasks:
            return
        drag = QtGui.QDrag(source)
        drag.setMimeData(make_drag_mime(tasks))
        # Copy only: another program must never take the file away from its folder
        drag.exec(QtCore.Qt.CopyAction)

    # ---------- Extra menu entries ----------

    def _on_task_extra_action(self, action: str, task_id: str):
        task = self.mgr.tasks.get(task_id)
        if task is None:
            return
        tr = self.tr.tr
        if action == "relocate":
            dlg = RelocateDialog(task, self.tr, self.cfg.settings.download_dir, self)
            try:
                if dlg.exec():
                    ok, err = self.mgr.relocate_task(task_id, dlg.le_dir.text().strip(), dlg.le_name.text().strip())
                    if not ok:
                        QtWidgets.QMessageBox.warning(self, tr("Error"), tr(err))
            finally:
                dlg.deleteLater()
        elif action == "find":
            self.find_moved_file_dialog(task_id)
        elif action == "connections":
            dlg = QtWidgets.QDialog(self)
            dlg.setObjectName("InfoDialog")
            dlg.setWindowTitle(tr("Connections"))
            form = QtWidgets.QFormLayout(dlg)
            spin = ConnectionsSpin(self.tr, task.max_connections)
            form.addRow(tr("Connections for this download") + ":", spin)
            btn = QtWidgets.QPushButton(tr("Save"))
            btn.setProperty("class", "primary")
            btn.clicked.connect(dlg.accept)
            form.addRow(btn)
            if dlg.exec():
                self.mgr.set_task_connections(task_id, spin.value())
            dlg.deleteLater()
        elif action == "copy_links":
            if task_id not in self._selected_ids:
                QtWidgets.QApplication.clipboard().setText(task.url)
            else:
                self.copy_selected_links()
        elif action == "cancel":
            self.mgr.cancel_task(task_id)
        elif action == "report":
            QtWidgets.QApplication.clipboard().setText(build_error_report(task, APP_NAME, APP_VERSION))
        elif hasattr(self, "run_full_action"):
            self.run_full_action(action, task)

    def frequent_sites(self, limit: int = 12) -> List[str]:
        """The hosts with the most downloads, for the search filters."""
        count = Counter(host_of(t.url) for t in self.mgr.tasks.values())
        count.pop("", None)
        return [h for h, _n in count.most_common(limit)]

    def find_moved_file_dialog(self, task_id: str):
        task, tr = self.mgr.tasks.get(task_id), self.tr.tr
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            hit = self.mgr.find_moved_file(task_id)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if hit and QtWidgets.QMessageBox.question(self, tr("Find Moved File"),
                                                  f"{tr('Is this the file?')}\n{hit}") == QtWidgets.QMessageBox.Yes:
            self.mgr.relink_file(task_id, hit)
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, tr("Find Moved File"), os.path.dirname(task.filepath) or self.cfg.settings.download_dir)
        if path:
            self.mgr.relink_file(task_id, os.path.normpath(path))

    def copy_selected_links(self):
        urls = [self.mgr.tasks[i].url for i in self.mgr.tasks if i in self._selected_ids]
        if urls:
            QtWidgets.QApplication.clipboard().setText("\n".join(urls))

    def open_connection_doctor(self):
        dlg = ConnectionDoctorDialog(self.cfg, self.tr, self.rpc_server, self)
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()

    # ---------- Messages ----------

    def error_summary(self, task) -> str:
        what, _todo, _action = explain_error(task.error_message, task.error_code)
        return self.tr.tr(what) if what else (task.error_message or task.url)[:120]

    def _on_network_waiting(self, task_id: str):
        pass  # the row shows the reason; a pop-up for every download would be noise

    def _on_task_file_moved(self, _task_id: str, ok: bool, error: str):
        if not ok:
            QtWidgets.QMessageBox.warning(self, self.tr.tr("Error"), error)
