# -*- coding: utf-8 -*-
"""Clean single-URL Add URL Dialog with HEAD probe preview for CAA Downloader Lite."""

import os
from typing import Dict, Optional

from PySide6 import QtCore, QtWidgets

from caa_downloader.core.reliability import remember_recent_dir
from caa_downloader.engines.http_segmented import ProbeResult, probe_url_head
from caa_downloader.i18n import Translations
from caa_downloader.storage.config import ConfigManager
from caa_downloader.ui.dialogs.task_tools import ConnectionsSpin, recent_folders_button
from caa_downloader.ui.theme import apply_card_shadow
from caa_downloader.utils import format_bytes, looks_like_url, normalize_url

_ACTIVE_PROBES: set = set()


class _ProbeWorker(QtCore.QThread):
    sig_probed = QtCore.Signal(str, object)

    def __init__(self, url: str, proxy: Optional[str], trust_env: bool, user_agent: str, headers: Dict[str, str]):
        super().__init__(None)
        self.url = url
        self.proxy = proxy
        self.trust_env = trust_env
        self.user_agent = user_agent
        self.headers = headers

    def run(self):
        res = probe_url_head(
            self.url,
            proxy=self.proxy,
            trust_env=self.trust_env,
            user_agent=self.user_agent,
            custom_headers=self.headers,
            timeout=8.0,
        )
        self.sig_probed.emit(self.url, res)


class AddUrlDialog(QtWidgets.QDialog):
    def __init__(self, cfg: ConfigManager, tr: Translations, parent=None, mgr=None):
        super().__init__(parent)
        self.cfg = cfg
        self.tr = tr
        self.mgr = mgr
        self.start_immediately = True
        self._probe_url = ""
        self._last_probe: Optional[ProbeResult] = None
        self._probe_worker: Optional[_ProbeWorker] = None
        self._preset_headers: Dict[str, str] = {}
        self._preset_filename = ""

        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Add URL"))
        self.setMinimumWidth(560)

        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)

        title = QtWidgets.QLabel(tr.tr("Add URL"))
        title.setObjectName("PageTitle")
        v.addWidget(title)

        self.le_url = QtWidgets.QLineEdit()
        self.le_url.setPlaceholderText(tr.tr("Paste a direct download URL (https://...)"))
        self.le_url.setMinimumHeight(38)
        v.addWidget(self.le_url)

        self.probe_card = QtWidgets.QFrame()
        self.probe_card.setObjectName("Card")
        apply_card_shadow(self.probe_card)
        pl = QtWidgets.QVBoxLayout(self.probe_card)
        pl.setContentsMargins(14, 10, 14, 10)
        pl.setSpacing(4)
        self.lbl_probe_title = QtWidgets.QLabel("")
        self.lbl_probe_title.setObjectName("TitleLabel")
        self.lbl_probe_meta = QtWidgets.QLabel("")
        self.lbl_probe_meta.setObjectName("MetaLabel")
        pl.addWidget(self.lbl_probe_title)
        pl.addWidget(self.lbl_probe_meta)
        self.probe_card.setVisible(False)
        v.addWidget(self.probe_card)

        opt = QtWidgets.QFrame()
        opt.setObjectName("Card")
        apply_card_shadow(opt)
        ov = QtWidgets.QVBoxLayout(opt)
        ov.setContentsMargins(14, 12, 14, 12)
        ov.setSpacing(10)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(8)
        lbl_dir = QtWidgets.QLabel(tr.tr("Save path") + ":")
        lbl_dir.setObjectName("MetaLabel")
        self.le_save_dir = QtWidgets.QLineEdit(cfg.settings.download_dir)
        btn_dir = QtWidgets.QPushButton(tr.tr("Browse"))
        btn_dir.setProperty("class", "subtle")
        btn_dir.clicked.connect(self._browse_dir)
        dir_row.addWidget(lbl_dir)
        dir_row.addWidget(self.le_save_dir, 1)
        dir_row.addWidget(btn_dir)
        self.btn_recent = recent_folders_button(cfg.settings, tr, self.le_save_dir.setText)
        dir_row.addWidget(self.btn_recent)
        ov.addLayout(dir_row)

        row2 = QtWidgets.QHBoxLayout()
        row2.setSpacing(10)
        lbl_rate = QtWidgets.QLabel(tr.tr("Speed limit") + ":")
        lbl_rate.setObjectName("MetaLabel")
        self.spin_rate = QtWidgets.QSpinBox()
        self.spin_rate.setRange(0, 10_000_000)
        self.spin_rate.setValue(cfg.settings.default_rate_limit_kbps)
        self.spin_rate.setSuffix(" KB/s")
        self.spin_rate.setSpecialValueText(tr.tr("Unlimited"))
        self.spin_rate.setFixedWidth(150)

        lbl_ref = QtWidgets.QLabel(tr.tr("Referer (optional)") + ":")
        lbl_ref.setObjectName("MetaLabel")
        self.le_referer = QtWidgets.QLineEdit()
        self.le_referer.setPlaceholderText("https://...")
        row2.addWidget(lbl_rate)
        row2.addWidget(self.spin_rate)
        lbl_conns = QtWidgets.QLabel(tr.tr("Connections") + ":")
        lbl_conns.setObjectName("MetaLabel")
        self.spin_connections = ConnectionsSpin(tr)
        row2.addWidget(lbl_conns)
        row2.addWidget(self.spin_connections)
        row2.addSpacing(8)
        row2.addWidget(lbl_ref)
        row2.addWidget(self.le_referer, 1)
        ov.addLayout(row2)
        v.addWidget(opt)

        btns = QtWidgets.QHBoxLayout()
        btns.setSpacing(8)
        btns.addStretch()
        b_cancel = QtWidgets.QPushButton(tr.tr("Cancel"))
        b_cancel.setProperty("class", "subtle")
        self.btn_later = QtWidgets.QPushButton(tr.tr("Download Later"))
        self.btn_later.setProperty("class", "subtle")
        self.btn_start = QtWidgets.QPushButton(tr.tr("Start Download"))
        self.btn_start.setProperty("class", "primary")
        self.btn_start.setDefault(True)
        btns.addWidget(b_cancel)
        btns.addWidget(self.btn_later)
        btns.addWidget(self.btn_start)
        v.addLayout(btns)

        b_cancel.clicked.connect(self.reject)
        self.btn_later.clicked.connect(self._accept_later)
        self.btn_start.clicked.connect(self._accept_start)

        self._debounce = QtCore.QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(380)
        self._debounce.timeout.connect(self._trigger_probe)
        self.le_url.textChanged.connect(lambda _t: self._debounce.start())

    def reset_for_open(self, initial_url: str = "", *, referer: str = "", extra_headers: Optional[Dict[str, str]] = None, filename: str = ""):
        self.start_immediately = True
        self._last_probe = None
        self._probe_url = ""
        self._preset_headers = dict(extra_headers or {})
        self._preset_filename = (filename or "").strip()
        self.probe_card.setVisible(False)
        self.spin_connections.setValue(0)
        self.btn_recent.setVisible(bool(self.cfg.settings.recent_dirs))
        self.le_save_dir.setText(self.cfg.settings.download_dir)
        self.le_referer.setText((referer or self._preset_headers.get("Referer") or "").strip())
        self.le_url.setText(initial_url.strip())
        self.le_url.setFocus()

    def _browse_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(
            self, self.tr.tr("Select download folder"), self.le_save_dir.text().strip() or self.cfg.settings.download_dir
        )
        if d:
            self.le_save_dir.setText(d)

    def _trigger_probe(self):
        self._debounce.stop()
        u = normalize_url(self.le_url.text().strip())
        if not looks_like_url(u):
            self.probe_card.setVisible(False)
            return
        self._probe_url = u
        self.lbl_probe_title.setText(self.tr.tr("Checking link info..."))
        self.lbl_probe_meta.setText(u)
        self.probe_card.setVisible(True)
        proxy, trust_env = self.mgr._resolve_proxy(u) if self.mgr is not None else (None, True)
        w = _ProbeWorker(u, proxy if proxy else None, trust_env, self.cfg.settings.user_agent, self.custom_headers())
        _ACTIVE_PROBES.add(w)
        w.sig_probed.connect(self._on_probe_done, QtCore.Qt.QueuedConnection)
        w.finished.connect(lambda wk=w: (_ACTIVE_PROBES.discard(wk), wk.deleteLater()))
        self._probe_worker = w
        w.start()

    def _on_probe_done(self, url: str, res: ProbeResult):
        if url != self._probe_url:
            return
        self._last_probe = res
        self.probe_card.setVisible(True)
        if not res.ok:
            self.lbl_probe_title.setText(self.tr.tr("Could not fetch file info"))
            self.lbl_probe_meta.setText(res.error or url)
            return
        self.lbl_probe_title.setText(self._preset_filename or res.filename or url)
        bits = [
            format_bytes(res.total) if res.total > 0 else self.tr.tr("Unknown size"),
            f"{self.tr.tr('Resume')}: {self.tr.tr('Yes') if res.accept_ranges else self.tr.tr('No')}",
        ]
        if res.mime_type:
            bits.append(res.mime_type)
        self.lbl_probe_meta.setText("  ·  ".join(bits))

    def _accept_start(self):
        self._debounce.stop()
        self.start_immediately = True
        remember_recent_dir(self.cfg.settings, self.save_dir())
        self.cfg.save()
        self.accept()

    def _accept_later(self):
        self._debounce.stop()
        self.start_immediately = False
        self.accept()

    def closeEvent(self, e):
        self._debounce.stop()
        w = self._probe_worker
        self._probe_worker = None
        if w is not None:
            try:
                w.sig_probed.disconnect(self._on_probe_done)
            except Exception:
                pass
        super().closeEvent(e)

    def url(self) -> str:
        return normalize_url(self.le_url.text().strip())

    def save_dir(self) -> str:
        return self.le_save_dir.text().strip() or self.cfg.settings.download_dir

    def custom_headers(self) -> Dict[str, str]:
        h = dict(self._preset_headers)
        ref = self.le_referer.text().strip()
        if ref:
            h["Referer"] = ref
        return h

    def probed_info(self) -> Optional[ProbeResult]:
        return self._last_probe if (self._last_probe and self._last_probe.ok) else None
