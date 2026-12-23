# -*- coding: utf-8 -*-
"""Compact Download File Info dialog for CAA Downloader Lite."""

import os

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.core.manager import DownloadManager
from caa_downloader.core.models import TaskStatus
from caa_downloader.core.url_router import classify_file_category
from caa_downloader.i18n import Translations
from caa_downloader.ui.dialogs.task_tools import ConnectionsSpin, error_text, make_selectable
from caa_downloader.ui.icons import tabular_font
from caa_downloader.ui.theme import apply_card_shadow, current_tokens, status_color
from caa_downloader.ui.widgets.progress import FileTypeIcon, SegmentedProgress
from caa_downloader.utils import format_bytes, format_eta, format_speed, looks_like_url, reveal_in_explorer


class DownloadInfoDialog(QtWidgets.QDialog):
    def __init__(self, mgr: DownloadManager, task_id: str, tr: Translations, parent=None):
        super().__init__(parent)
        self.mgr = mgr
        self.task_id = task_id
        self.tr = tr
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Download File Info"))
        self.setMinimumSize(540, 400)

        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)

        hdr_card = QtWidgets.QFrame()
        hdr_card.setObjectName("Card")
        apply_card_shadow(hdr_card)
        hl = QtWidgets.QHBoxLayout(hdr_card)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(12)
        self.icon = FileTypeIcon()
        hl.addWidget(self.icon)
        col = QtWidgets.QVBoxLayout()
        self.lbl_name = QtWidgets.QLabel()
        self.lbl_name.setObjectName("TitleLabel")
        self.lbl_url = QtWidgets.QLabel()
        self.lbl_url.setObjectName("MetaLabel")
        self.lbl_url.setWordWrap(True)
        make_selectable(self.lbl_name, tr, self.lbl_name.text)
        make_selectable(self.lbl_url, tr, self.lbl_url.text)
        self.lbl_error = QtWidgets.QLabel()
        self.lbl_error.setWordWrap(True)
        make_selectable(self.lbl_error, tr, self.lbl_error.text)
        col.addWidget(self.lbl_name)
        col.addWidget(self.lbl_url)
        col.addWidget(self.lbl_error)
        hl.addLayout(col, 1)
        self.lbl_badge = QtWidgets.QLabel()
        hl.addWidget(self.lbl_badge)
        v.addWidget(hdr_card)

        prog_card = QtWidgets.QFrame()
        prog_card.setObjectName("Card")
        apply_card_shadow(prog_card)
        pl = QtWidgets.QVBoxLayout(prog_card)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(10)
        self.seg_bar = SegmentedProgress(segments=12, height=11)
        pl.addWidget(self.seg_bar)

        stats = QtWidgets.QHBoxLayout()
        self.lbl_pct = QtWidgets.QLabel("0%")
        self.lbl_pct.setObjectName("BigStat")
        tabular_font(self.lbl_pct)
        self.lbl_speed = QtWidgets.QLabel("--")
        tabular_font(self.lbl_speed)
        self.lbl_size = QtWidgets.QLabel("--")
        tabular_font(self.lbl_size)
        self.lbl_eta = QtWidgets.QLabel("--")
        tabular_font(self.lbl_eta)
        stats.addWidget(self.lbl_pct)
        stats.addStretch()
        stats.addWidget(self.lbl_speed)
        stats.addSpacing(12)
        stats.addWidget(self.lbl_size)
        stats.addSpacing(12)
        stats.addWidget(self.lbl_eta)
        pl.addLayout(stats)

        lim_row = QtWidgets.QHBoxLayout()
        lbl_l = QtWidgets.QLabel(tr.tr("Speed limit") + ":")
        lbl_l.setObjectName("MetaLabel")
        self.spin_limit = QtWidgets.QSpinBox()
        self.spin_limit.setRange(0, 10_000_000)
        self.spin_limit.setSuffix(" KB/s")
        self.spin_limit.setSpecialValueText(tr.tr("Unlimited"))
        self.spin_limit.setFixedWidth(150)
        btn_apply = QtWidgets.QPushButton(tr.tr("Apply"))
        btn_apply.setProperty("class", "subtle")
        btn_apply.clicked.connect(lambda: self.mgr.set_task_rate_limit(self.task_id, self.spin_limit.value()))
        lbl_c = QtWidgets.QLabel(tr.tr("Connections") + ":")
        lbl_c.setObjectName("MetaLabel")
        task0 = mgr.tasks.get(task_id)
        self.spin_connections = ConnectionsSpin(tr, task0.max_connections if task0 else 0)
        self.spin_connections.editingFinished.connect(
            lambda: self.mgr.set_task_connections(self.task_id, self.spin_connections.value()))
        btn_refresh = QtWidgets.QPushButton(tr.tr("Refresh Download Address"))
        btn_refresh.setProperty("class", "subtle")
        btn_refresh.clicked.connect(self._refresh_address)
        lim_row.addWidget(lbl_l)
        lim_row.addWidget(self.spin_limit)
        lim_row.addWidget(btn_apply)
        lim_row.addWidget(lbl_c)
        lim_row.addWidget(self.spin_connections)
        lim_row.addStretch()
        lim_row.addWidget(btn_refresh)
        pl.addLayout(lim_row)
        v.addWidget(prog_card)
        v.addStretch()

        foot = QtWidgets.QHBoxLayout()
        self.btn_folder = QtWidgets.QPushButton(tr.tr("Open folder"))
        self.btn_folder.setProperty("class", "subtle")
        self.btn_folder.clicked.connect(self._open_folder)
        self.btn_pause = QtWidgets.QPushButton(tr.tr("Pause"))
        self.btn_pause.setProperty("class", "primary")
        self.btn_pause.clicked.connect(self._toggle_pause)
        self.btn_cancel = QtWidgets.QPushButton(tr.tr("Cancel"))
        self.btn_cancel.setProperty("class", "neutral")
        self.btn_cancel.clicked.connect(self._cancel_task)
        foot.addWidget(self.btn_folder)
        foot.addStretch()
        foot.addWidget(self.btn_cancel)
        foot.addWidget(self.btn_pause)
        v.addLayout(foot)

        self.mgr.sig_task_updated.connect(self._on_updated)
        self._refresh()

    def _on_updated(self, tid: str):
        if tid == self.task_id:
            self._refresh()

    def _refresh(self):
        task = self.mgr.tasks.get(self.task_id)
        if not task:
            self.close()
            return
        tr = self.tr.tr
        col = status_color(task.status)
        name = task.title or os.path.basename(task.filepath or task.last_temp_file) or task.url
        self.lbl_name.setText(name)
        self.lbl_url.setText(task.url)
        note = ""
        if task.status == TaskStatus.ERROR:
            note = error_text(self.tr, task)
        elif task.error_code == "offline":
            note = tr("Waiting for the network")
        elif task.status == TaskStatus.DOWNLOADING and task.downloaded > 0 and not task.accept_ranges:
            note = tr("No resume: pausing starts over")
        self.lbl_error.setText(note)
        self.lbl_error.setVisible(bool(note))
        cat = classify_file_category(path=task.filepath or task.last_temp_file, title=task.title, url=task.url, mime=task.mime_type)
        self.icon.set_state(cat, task.status)
        self.lbl_badge.setText(task.status.capitalize())
        self.lbl_badge.setStyleSheet(
            f"background:{current_tokens()['accent_soft']}; color:{col}; border:1px solid {col}; "
            "border-radius:10px; padding:3px 10px; font-weight:700; font-size:11.5px;"
        )
        pct = 100.0 if task.status == TaskStatus.COMPLETED else float(task.progress_percent or 0.0)
        self.seg_bar.set_color(col)
        if task.segments_snapshot and task.total > 0:
            self.seg_bar.set_segments_data(task.segments_snapshot, task.total)
        else:
            self.seg_bar.set_value(pct)
        self.lbl_pct.setText(f"{pct:.1f}%")
        self.lbl_speed.setText(format_speed(task.speed) if task.status == TaskStatus.DOWNLOADING else "--")
        self.lbl_size.setText(f"{format_bytes(task.downloaded)} / {format_bytes(task.total)}" if task.total else format_bytes(task.downloaded))
        self.lbl_eta.setText(format_eta(task.eta) if task.status == TaskStatus.DOWNLOADING else "--")
        self.spin_limit.blockSignals(True)
        self.spin_limit.setValue(int(task.rate_limit_kbps or 0))
        self.spin_limit.blockSignals(False)
        self.btn_pause.setText(tr("Pause") if task.status == TaskStatus.DOWNLOADING else tr("Resume"))
        self.btn_pause.setVisible(task.status != TaskStatus.COMPLETED)

    def _toggle_pause(self):
        task = self.mgr.tasks.get(self.task_id)
        if not task:
            return
        if task.status == TaskStatus.DOWNLOADING:
            win = next((w for w in QtWidgets.QApplication.topLevelWidgets()
                        if hasattr(w, "confirm_pause") and w.mgr is self.mgr), None)
            if win is None or win.confirm_pause([self.task_id], parent=self):
                self.mgr.pause_task(self.task_id)
        else:
            self.mgr.resume_task(self.task_id)

    def _cancel_task(self):
        self.mgr.cancel_task(self.task_id)
        self.close()

    def _open_folder(self):
        task = self.mgr.tasks.get(self.task_id)
        if not task:
            return
        p = task.filepath or task.last_temp_file or task.save_dir or self.mgr.config.settings.download_dir
        if not reveal_in_explorer(p):
            folder = p if os.path.isdir(p) else os.path.dirname(p)
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder or self.mgr.config.settings.download_dir))

    def _refresh_address(self):
        task = self.mgr.tasks.get(self.task_id)
        if not task:
            return
        new_url, ok = QtWidgets.QInputDialog.getText(
            self, self.tr.tr("Refresh Download Address"), self.tr.tr("Enter the new download link for this file:"), text=task.url
        )
        new_url = (new_url or "").strip()
        if ok and new_url and looks_like_url(new_url):
            success, err = self.mgr.refresh_task_url(self.task_id, new_url, validate=True)
            if not success:
                QtWidgets.QMessageBox.warning(self, self.tr.tr("Error"), err or self.tr.tr("Download failed"))
