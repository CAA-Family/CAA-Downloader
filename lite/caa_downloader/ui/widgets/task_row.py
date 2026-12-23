# -*- coding: utf-8 -*-
"""Clean Lite download row widget with hover actions & context menu."""

import os
import time

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import COL_ACTIONS_W, COL_ETA_W, COL_SIZE_W, COL_SPEED_W
from caa_downloader.core.models import DownloadTask, TaskStatus
from caa_downloader.core.url_router import classify_file_category
from caa_downloader.i18n import Translations
from caa_downloader.ui.icons import line_icon, tabular_font
from caa_downloader.ui.dialogs.task_tools import error_text
from caa_downloader.ui.task_extras import add_extra_actions
from caa_downloader.ui.theme import current_tokens, status_color
from caa_downloader.ui.widgets.progress import FileTypeIcon, SlimProgress
from caa_downloader.utils import format_bytes, format_eta, format_speed


class TaskWidget(QtWidgets.QFrame):
    sig_pause = QtCore.Signal(str)
    sig_resume = QtCore.Signal(str)
    sig_delete = QtCore.Signal(str, bool)
    sig_open_folder = QtCore.Signal(str)
    sig_open_file = QtCore.Signal(str)
    sig_clicked = QtCore.Signal(str, object)
    sig_info = QtCore.Signal(str)
    sig_refresh_url = QtCore.Signal(str)

    def __init__(self, task: DownloadTask, tr: Translations, parent=None):
        super().__init__(parent)
        self.task = task
        self.tr = tr
        self._hovered = False
        self._selected = False
        self.setObjectName("TaskCard")
        self.setProperty("selected", "false")
        self.setFixedHeight(74)
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._open_menu)

        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(12)

        self.icon = FileTypeIcon()
        h.addWidget(self.icon)

        col_name = QtWidgets.QVBoxLayout()
        col_name.setSpacing(3)
        self.lbl_title = QtWidgets.QLabel()
        self.lbl_title.setObjectName("TitleLabel")
        self.lbl_sub = QtWidgets.QLabel()
        self.lbl_sub.setObjectName("MetaLabel")
        col_name.addWidget(self.lbl_title)
        col_name.addWidget(self.lbl_sub)
        h.addLayout(col_name, 5)

        col_prog = QtWidgets.QVBoxLayout()
        col_prog.setSpacing(5)
        self.lbl_pct = QtWidgets.QLabel("0%")
        tabular_font(self.lbl_pct)
        self.lbl_pct.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.bar = SlimProgress(height=6)
        col_prog.addWidget(self.lbl_pct)
        col_prog.addWidget(self.bar)
        h.addLayout(col_prog, 3)

        self.lbl_speed = QtWidgets.QLabel("--")
        self.lbl_speed.setFixedWidth(COL_SPEED_W)
        tabular_font(self.lbl_speed)
        self.lbl_speed.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        h.addWidget(self.lbl_speed)

        self.lbl_eta = QtWidgets.QLabel("--")
        self.lbl_eta.setFixedWidth(COL_ETA_W)
        tabular_font(self.lbl_eta)
        self.lbl_eta.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        h.addWidget(self.lbl_eta)

        self.lbl_size = QtWidgets.QLabel("--")
        self.lbl_size.setFixedWidth(COL_SIZE_W)
        tabular_font(self.lbl_size)
        self.lbl_size.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        h.addWidget(self.lbl_size)

        self.actions_box = QtWidgets.QWidget()
        self.actions_box.setObjectName("RowActions")
        self.actions_box.setFixedWidth(COL_ACTIONS_W)
        al = QtWidgets.QHBoxLayout(self.actions_box)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(4)
        al.addStretch()
        self.btn_toggle = self._make_btn("pause", tr.tr("Pause"))
        self.btn_open = self._make_btn("folder", tr.tr("Open folder"))
        self.btn_more = self._make_btn("more", tr.tr("More"))
        al.addWidget(self.btn_toggle)
        al.addWidget(self.btn_open)
        al.addWidget(self.btn_more)
        h.addWidget(self.actions_box)

        self.btn_toggle.clicked.connect(self._on_toggle)
        self.btn_open.clicked.connect(lambda: self.sig_open_folder.emit(self.task.id))
        self.btn_more.clicked.connect(lambda: self._open_menu(self.btn_more.mapTo(self, QtCore.QPoint(0, 28))))

        self._set_hover(False)
        self.update_task(task)

    def _make_btn(self, icon_name: str, tip: str) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton()
        b.setObjectName("RowBtn")
        b.setFixedSize(30, 30)
        b.setToolTip(tip)
        b.setCursor(QtCore.Qt.PointingHandCursor)
        b.setFocusPolicy(QtCore.Qt.NoFocus)
        b._icon_name = icon_name
        b.setIcon(line_icon(icon_name, current_tokens()["icon_fg"], 15))
        b.setIconSize(QtCore.QSize(15, 15))
        return b

    def set_selected(self, on: bool):
        on_b = bool(on)
        if self._selected == on_b:
            return
        self._selected = on_b
        self.setProperty("selected", "true" if on_b else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def refresh_theme(self):
        fg = current_tokens()["icon_fg"]
        for b in (self.btn_toggle, self.btn_open, self.btn_more):
            b.setIcon(line_icon(b._icon_name, fg, 15))
        self.update_task(self.task)

    def _set_hover(self, on: bool):
        self._hovered = on
        show_toggle = on and self.task.status != TaskStatus.COMPLETED
        self.btn_toggle.setVisible(show_toggle)
        self.btn_open.setVisible(on)
        self.btn_more.setVisible(on)

    def enterEvent(self, e):
        self._set_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._set_hover(False)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self.sig_clicked.emit(self.task.id, e.modifiers())
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            if self.task.status == TaskStatus.COMPLETED:
                self.sig_open_file.emit(self.task.id)
            else:
                self.sig_info.emit(self.task.id)
        super().mouseDoubleClickEvent(e)

    def _on_toggle(self):
        if self.task.status == TaskStatus.DOWNLOADING:
            self.sig_pause.emit(self.task.id)
        else:
            self.sig_resume.emit(self.task.id)

    def _open_menu(self, pos):
        tr = self.tr.tr
        menu = QtWidgets.QMenu(self)
        if self.task.status == TaskStatus.DOWNLOADING:
            menu.addAction(tr("Pause"), lambda: self.sig_pause.emit(self.task.id))
        elif self.task.status != TaskStatus.COMPLETED:
            menu.addAction(tr("Resume"), lambda: self.sig_resume.emit(self.task.id))
        menu.addAction(tr("Download details"), lambda: self.sig_info.emit(self.task.id))
        menu.addAction(tr("Refresh Download Address"), lambda: self.sig_refresh_url.emit(self.task.id))
        menu.addSeparator()
        if self.task.status == TaskStatus.COMPLETED:
            menu.addAction(tr("Open file"), lambda: self.sig_open_file.emit(self.task.id))
        menu.addAction(tr("Open folder"), lambda: self.sig_open_folder.emit(self.task.id))
        menu.addAction(tr("Copy URL"), lambda: QtWidgets.QApplication.clipboard().setText(self.task.url))
        add_extra_actions(menu, self.task, tr)
        menu.addSeparator()
        menu.addAction(tr("Delete from list"), lambda: self.sig_delete.emit(self.task.id, False))
        menu.addAction(tr("Delete with file"), lambda: self.sig_delete.emit(self.task.id, True))
        menu.exec(self.mapToGlobal(pos))

    def update_task(self, task: DownloadTask):
        self.task = task
        t = current_tokens()
        tr = self.tr.tr
        name = task.title or os.path.basename(task.filepath or task.last_temp_file) or task.url
        self.lbl_title.setText(name)
        cat = classify_file_category(path=task.filepath or task.last_temp_file, title=task.title, url=task.url, mime=task.mime_type)
        self.icon.set_state(cat, task.status)

        st_map = {
            TaskStatus.QUEUED: tr("Queued"),
            TaskStatus.DOWNLOADING: tr("Downloading"),
            TaskStatus.PAUSED: tr("Paused"),
            TaskStatus.COMPLETED: tr("Completed"),
            TaskStatus.ERROR: tr("Error"),
            TaskStatus.CANCELED: tr("Canceled"),
        }
        ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(task.added_time)) if task.added_time else ""
        sub_parts = [st_map.get(task.status, task.status)]
        if task.status == TaskStatus.ERROR and task.error_message:
            sub_parts = [f"{tr('Error')}: {error_text(self.tr, task)[:110]}"]
        elif task.error_code == "offline":
            sub_parts = [tr("Waiting for the network")]
        if ts:
            sub_parts.append(ts)
        self.lbl_sub.setText("  ·  ".join(sub_parts))

        pct = 100.0 if task.status == TaskStatus.COMPLETED else float(task.progress_percent or 0.0)
        self.bar.set_color(status_color(task.status))
        self.bar.set_value(pct)
        self.bar.set_shimmer(task.status == TaskStatus.DOWNLOADING)
        self.lbl_pct.setText(f"{pct:.0f}%")
        self.lbl_pct.setStyleSheet(f"color:{status_color(task.status)};")

        self.lbl_speed.setText(format_speed(task.speed) if task.status == TaskStatus.DOWNLOADING else "--")
        self.lbl_eta.setText(format_eta(task.eta) if task.status == TaskStatus.DOWNLOADING else "--")
        if task.total > 0:
            self.lbl_size.setText(f"{format_bytes(task.downloaded)} / {format_bytes(task.total)}" if task.status != TaskStatus.COMPLETED else format_bytes(task.total))
        elif task.downloaded > 0:
            self.lbl_size.setText(format_bytes(task.downloaded))
        else:
            self.lbl_size.setText("--")

        ic = "pause" if task.status == TaskStatus.DOWNLOADING else "play"
        self.btn_toggle._icon_name = ic
        self.btn_toggle.setIcon(line_icon(ic, t["icon_fg"], 15))
        self.btn_toggle.setToolTip(tr("Pause") if ic == "pause" else tr("Resume"))
        self._set_hover(self._hovered)
