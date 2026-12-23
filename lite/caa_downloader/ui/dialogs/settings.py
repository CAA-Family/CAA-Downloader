# -*- coding: utf-8 -*-
"""Clean Lite Settings Dialog: General, Connection, Proxy & Browser, and 2 Base Themes."""

import os
from typing import Dict, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import (
    APP_FULL_URL,
    APP_GITHUB_URL,
    APP_LINKS_URL,
    APP_SUPPORT_URL,
    APP_TELEGRAM_URL,
)
from caa_downloader.i18n import SUPPORTED_LANGS, Translations
from caa_downloader.integrations.native_host import (
    browser_extension_dir,
    detect_installed_browsers,
    native_host_status,
    register_native_host,
    unregister_native_host,
)
from caa_downloader.integrations.rpc_server import generate_rpc_token
from caa_downloader.paths import ensure_dir
from caa_downloader.storage.config import ConfigManager
from caa_downloader.ui.dialogs.task_tools import AdvancedSettings, ProxyRules
from caa_downloader.ui.icons import line_icon
from caa_downloader.ui.theme import (
    THEME_META,
    THEME_ORDER,
    THEMES,
    apply_app_theme,
    apply_card_shadow,
    compose_tokens,
    current_tokens,
    resolve_theme_id,
)
from caa_downloader.ui.widgets.toggle_switch import ToggleSwitch

_ACTIVE_PROBES: set = set()


class _EnvProbeWorker(QtCore.QThread):
    sig_ready = QtCore.Signal(dict)

    def run(self):
        data = {}
        try:
            data["browsers"] = [b["name"] for b in detect_installed_browsers() if b.get("installed")]
        except Exception:
            data["browsers"] = []
        try:
            data["native_host"] = any(native_host_status().values())
        except Exception:
            data["native_host"] = False
        self.sig_ready.emit(data)


class _ThemePreviewCanvas(QtWidgets.QWidget):
    def __init__(self, theme_id: str, parent=None):
        super().__init__(parent)
        self._tokens = compose_tokens(theme_id)
        self.setFixedHeight(68)

    def paintEvent(self, _e):
        t = self._tokens
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QtGui.QPainterPath()
        clip.addRoundedRect(r, 9, 9)
        p.setClipPath(clip)
        p.fillRect(r, QtGui.QColor(t["preview_bg"]))
        p.fillRect(QtCore.QRectF(r.left(), r.top(), r.width(), 16.0), QtGui.QColor(t["preview_side"]))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(t["accent"]))
        p.drawRoundedRect(QtCore.QRectF(r.left() + 8, r.top() + 4.5, 26, 7), 3.5, 3.5)
        p.fillRect(QtCore.QRectF(r.left(), r.top() + 16, 46, r.height() - 16), QtGui.QColor(t["preview_side"]))
        cx, cw = r.left() + 54, r.width() - 62
        for idx, prog in enumerate((0.70, 0.35)):
            cy = r.top() + 22 + idx * 21
            p.setBrush(QtGui.QColor(t["preview_card"]))
            p.setPen(QtGui.QPen(QtGui.QColor(t["border_solid"]), 0.7))
            p.drawRoundedRect(QtCore.QRectF(cx, cy, cw, 17), 4.5, 4.5)
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(QtGui.QColor(t["progress_accent"]))
            p.drawRoundedRect(QtCore.QRectF(cx + 6, cy + 10.5, (cw - 12) * prog, 3.0), 1.5, 1.5)
        p.setClipping(False)
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(t["border_solid"]), 1.0))
        p.drawRoundedRect(r, 9, 9)


class _ThemeCardButton(QtWidgets.QPushButton):
    def __init__(self, theme_id: str, label: str, desc: str, mode_label: str, is_light: bool, parent=None):
        super().__init__(parent)
        self.theme_id = theme_id
        self._last_selected = False
        self.setObjectName("ThemeCard")
        self.setCheckable(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.setProperty("selected", "false")
        self.setMinimumHeight(134)

        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(10, 9, 10, 9)
        v.setSpacing(6)
        v.addWidget(_ThemePreviewCanvas(theme_id))
        hdr = QtWidgets.QHBoxLayout()
        lbl_name = QtWidgets.QLabel(label)
        lbl_name.setObjectName("TitleLabel")
        lbl_mode = QtWidgets.QLabel(mode_label)
        lbl_mode.setObjectName("ThemeModeBadge")
        lbl_mode.setProperty("mode_kind", "light" if is_light else "dark")
        self.lbl_check = QtWidgets.QLabel("")
        self.lbl_check.setFixedSize(16, 16)
        hdr.addWidget(lbl_name)
        hdr.addWidget(lbl_mode)
        hdr.addStretch()
        hdr.addWidget(self.lbl_check)
        v.addLayout(hdr)
        lbl_desc = QtWidgets.QLabel(desc)
        lbl_desc.setObjectName("MetaLabel")
        lbl_desc.setWordWrap(True)
        v.addWidget(lbl_desc)

    def set_selected(self, on: bool):
        on_b = bool(on)
        self.setChecked(on_b)
        self.lbl_check.setPixmap(
            line_icon("check", current_tokens()["accent"], 15).pixmap(15, 15) if on_b else QtGui.QPixmap()
        )
        if on_b != self._last_selected:
            self._last_selected = on_b
            self.setProperty("selected", "true" if on_b else "false")
            self.style().unpolish(self)
            self.style().polish(self)


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, cfg: ConfigManager, tr: Translations, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.tr = tr
        self._lang_changed = False
        self._orig_theme = resolve_theme_id(cfg.settings.theme)
        self.selected_theme = self._orig_theme
        self._closed = False
        self._probe_worker: Optional[_EnvProbeWorker] = None
        self._user_touched_nh = False
        self._native_host_initial = False
        self._theme_cards: Dict[str, _ThemeCardButton] = {}

        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Settings — CAA Downloader Lite"))
        self.setMinimumSize(780, 560)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        side = QtWidgets.QFrame()
        side.setObjectName("SettingsSidebar")
        side.setFixedWidth(210)
        sv = QtWidgets.QVBoxLayout(side)
        sv.setContentsMargins(12, 16, 12, 14)
        sv.setSpacing(4)
        lbl_head = QtWidgets.QLabel(tr.tr("Settings"))
        lbl_head.setObjectName("PageTitle")
        sv.addWidget(lbl_head)

        self._nav_group = QtWidgets.QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self.stack = QtWidgets.QStackedWidget()

        sections = [
            ("general", "gear", "#0D9488", tr.tr("General"), self._page_general()),
            ("speed", "bolt", "#3B82F6", tr.tr("Connection & Speed"), self._page_connection()),
            ("network", "globe", "#8B5CF6", tr.tr("Proxy & Network"), self._page_network()),
            ("appearance", "palette", "#10B981", tr.tr("Appearance & Themes"), self._page_appearance()),
            ("advanced", "gear", "#64748B", tr.tr("Advanced"), self._page_advanced()),
        ]
        for idx, (_key, ic, col, label, page_w) in enumerate(sections):
            btn = QtWidgets.QPushButton("  " + label.replace("&", "&&"))
            btn.setObjectName("SettingsNavItem")
            btn.setCheckable(True)
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.setIcon(line_icon(ic, col, 17))
            btn.setIconSize(QtCore.QSize(17, 17))
            self._nav_group.addButton(btn, idx)
            sv.addWidget(btn)
            self.stack.addWidget(page_w)
        sv.addStretch()
        self._nav_group.button(0).setChecked(True)
        self._nav_group.idClicked.connect(self.stack.setCurrentIndex)

        body.addWidget(side)
        sep_v = QtWidgets.QFrame()
        sep_v.setObjectName("VSep")
        body.addWidget(sep_v)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

        sep_h = QtWidgets.QFrame()
        sep_h.setObjectName("HSep")
        root.addWidget(sep_h)
        foot = QtWidgets.QFrame()
        foot.setObjectName("StatusBar")
        fl = QtWidgets.QHBoxLayout(foot)
        fl.setContentsMargins(18, 12, 18, 12)
        fl.addStretch()
        bc = QtWidgets.QPushButton(tr.tr("Cancel"))
        bc.setProperty("class", "subtle")
        bc.clicked.connect(self.reject)
        bs = QtWidgets.QPushButton(tr.tr("Save"))
        bs.setProperty("class", "primary")
        bs.clicked.connect(self.accept)
        fl.addWidget(bc)
        fl.addWidget(bs)
        root.addWidget(foot)

        self._sync_theme_cards()
        self._probe_timer = QtCore.QTimer(self)
        self._probe_timer.setSingleShot(True)
        self._probe_timer.setInterval(0)
        self._probe_timer.timeout.connect(self._start_env_probe)
        self._probe_timer.start()

    def _start_env_probe(self):
        if self._closed:
            return
        w = _EnvProbeWorker(None)
        _ACTIVE_PROBES.add(w)
        w.sig_ready.connect(self._apply_env_probe, QtCore.Qt.QueuedConnection)
        w.finished.connect(lambda wk=w: (_ACTIVE_PROBES.discard(wk), wk.deleteLater()))
        self._probe_worker = w
        w.start()

    def _stop_env_probe(self):
        self._closed = True
        self._probe_timer.stop()
        w = self._probe_worker
        self._probe_worker = None
        if w is not None:
            try:
                w.sig_ready.disconnect(self._apply_env_probe)
            except Exception:
                pass

    def _apply_env_probe(self, data: dict):
        if self._closed:
            return
        detected = data.get("browsers") or []
        self.lbl_browsers.setText(
            f"{self.tr.tr('Detected browsers')}: {', '.join(detected) if detected else self.tr.tr('None detected')}"
        )
        if not self._user_touched_nh:
            nh = bool(data.get("native_host", False))
            self._native_host_initial = nh
            self.cb_native_host.blockSignals(True)
            self.cb_native_host.setChecked(nh)
            self.cb_native_host.blockSignals(False)

    def done(self, result: int):
        self._stop_env_probe()
        super().done(result)

    def closeEvent(self, e):
        self._stop_env_probe()
        super().closeEvent(e)

    def _wrap_page(self, title_text: str, cards):
        inner = QtWidgets.QWidget()
        inner.setObjectName("ScrollContent")
        v = QtWidgets.QVBoxLayout(inner)
        v.setContentsMargins(22, 16, 22, 16)
        v.setSpacing(12)
        hdr = QtWidgets.QLabel(title_text)
        hdr.setObjectName("PageTitle")
        v.addWidget(hdr)
        for c in cards:
            v.addWidget(c)
        v.addStretch()
        sa = QtWidgets.QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(inner)
        return sa

    def _make_card(self, caption: str):
        card = QtWidgets.QFrame()
        card.setObjectName("SettingsCard")
        apply_card_shadow(card)
        v = QtWidgets.QVBoxLayout(card)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        lbl = QtWidgets.QLabel(caption)
        lbl.setObjectName("SectionTitle")
        v.addWidget(lbl)
        return card, v

    def _page_general(self):
        s, tr = self.cfg.settings, self.tr
        c1, v1 = self._make_card(tr.tr("Downloads & Language"))
        form = QtWidgets.QFormLayout()
        self.le_dir = QtWidgets.QLineEdit(s.download_dir)
        btn_b = QtWidgets.QPushButton(tr.tr("Browse"))
        btn_b.setProperty("class", "subtle")
        btn_b.clicked.connect(self._choose_dir)
        hd = QtWidgets.QHBoxLayout()
        hd.addWidget(self.le_dir, 1)
        hd.addWidget(btn_b)
        wd = QtWidgets.QWidget()
        wd.setObjectName("ScrollContent")
        wd.setLayout(hd)
        self.cb_lang = QtWidgets.QComboBox()
        for code, name in SUPPORTED_LANGS:
            self.cb_lang.addItem(name, code)
        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(s.language)))
        form.addRow(tr.tr("Download folder") + ":", wd)
        form.addRow(tr.tr("Language") + ":", self.cb_lang)
        v1.addLayout(form)
        self.cb_clipboard = ToggleSwitch(tr.tr("Watch clipboard for links"))
        self.cb_clipboard.setChecked(s.clipboard_watch)
        self.cb_notify = ToggleSwitch(tr.tr("Show completion notifications"))
        self.cb_notify.setChecked(s.notify)
        v1.addWidget(self.cb_clipboard)
        v1.addWidget(self.cb_notify)

        c2, v2 = self._make_card(tr.tr("About & Support"))
        lrow = QtWidgets.QHBoxLayout()
        for key, url in (
            ("GitHub", APP_GITHUB_URL),
            ("Telegram Channel", APP_TELEGRAM_URL),
            ("Contact / Support", APP_SUPPORT_URL),
            ("All Links", APP_LINKS_URL),
            ("Full Edition", APP_FULL_URL),
        ):
            b = QtWidgets.QPushButton(tr.tr(key))
            b.setProperty("class", "subtle")
            b.clicked.connect(lambda _=False, u=url: QtGui.QDesktopServices.openUrl(QtCore.QUrl(u)))
            lrow.addWidget(b)
        lrow.addStretch()
        v2.addLayout(lrow)
        return self._wrap_page(tr.tr("General"), [c1, c2])

    def _page_connection(self):
        s, tr = self.cfg.settings, self.tr
        c1, v1 = self._make_card(tr.tr("Multi-Connection Engine"))
        form = QtWidgets.QFormLayout()
        self.spin_conc = QtWidgets.QSpinBox()
        self.spin_conc.setRange(1, 8)
        self.spin_conc.setValue(s.concurrent_limit)
        self.spin_max_conns = QtWidgets.QSpinBox()
        self.spin_max_conns.setRange(1, 16)
        self.spin_max_conns.setValue(s.max_connections)
        self.spin_global_rate = QtWidgets.QSpinBox()
        self.spin_global_rate.setRange(0, 10_000_000)
        self.spin_global_rate.setSuffix(" KB/s")
        self.spin_global_rate.setSpecialValueText(tr.tr("Unlimited"))
        self.spin_global_rate.setValue(s.global_rate_limit_kbps)
        self.spin_rate = QtWidgets.QSpinBox()
        self.spin_rate.setRange(0, 10_000_000)
        self.spin_rate.setSuffix(" KB/s")
        self.spin_rate.setSpecialValueText(tr.tr("Unlimited"))
        self.spin_rate.setValue(s.default_rate_limit_kbps)
        form.addRow(tr.tr("Concurrent downloads") + ":", self.spin_conc)
        form.addRow(tr.tr("Connections per download") + ":", self.spin_max_conns)
        form.addRow(tr.tr("Global speed limit") + ":", self.spin_global_rate)
        form.addRow(tr.tr("Default per-task speed limit") + ":", self.spin_rate)
        v1.addLayout(form)
        return self._wrap_page(tr.tr("Connection & Speed"), [c1])

    def _page_network(self):
        s, tr = self.cfg.settings, self.tr
        c1, v1 = self._make_card(tr.tr("Proxy"))
        form = QtWidgets.QFormLayout()
        self.cb_proxy_mode = QtWidgets.QComboBox()
        for lbl, val in ((tr.tr("System Proxy"), "system"), (tr.tr("Custom Proxy"), "custom"),
                         (tr.tr("Browser Proxy"), "browser"), (tr.tr("No Proxy"), "none")):
            self.cb_proxy_mode.addItem(lbl, val)
        self.cb_proxy_mode.setCurrentIndex(max(0, self.cb_proxy_mode.findData(s.proxy_mode)))
        self.cb_protocol = QtWidgets.QComboBox()
        for p in ("http", "https", "socks5"):
            self.cb_protocol.addItem(p.upper(), p)
        self.cb_protocol.setCurrentIndex(max(0, self.cb_protocol.findData(s.proxy_protocol)))
        self.le_host = QtWidgets.QLineEdit(s.proxy_host)
        self.le_port = QtWidgets.QLineEdit(s.proxy_port)
        form.addRow(tr.tr("Proxy Mode") + ":", self.cb_proxy_mode)
        form.addRow(tr.tr("Protocol") + ":", self.cb_protocol)
        form.addRow(tr.tr("Host / IP") + ":", self.le_host)
        form.addRow(tr.tr("Port") + ":", self.le_port)
        self._proxy_rules = ProxyRules(form, self.cb_proxy_mode, s, tr)
        v1.addLayout(form)

        c2, v2 = self._make_card(tr.tr("Browser Integration"))
        self.lbl_browsers = QtWidgets.QLabel(f"{tr.tr('Detected browsers')}: {tr.tr('Checking...')}")
        self.lbl_browsers.setObjectName("MetaLabel")
        self.cb_native_host = ToggleSwitch(tr.tr("Automatic browser connection (Auto-Launch)"))
        self.cb_native_host.toggled.connect(lambda _on: setattr(self, "_user_touched_nh", True))
        btn_ext = QtWidgets.QPushButton(tr.tr("Open Extension Folder"))
        btn_ext.setProperty("class", "subtle")
        btn_doctor = QtWidgets.QPushButton(tr.tr("Browser Connection Check"))
        btn_doctor.setProperty("class", "subtle")
        btn_doctor.setVisible(hasattr(self.parent(), "open_connection_doctor"))
        btn_doctor.clicked.connect(lambda: self.parent().open_connection_doctor())
        btn_ext.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(browser_extension_dir())))
        self.cb_rpc_enabled = ToggleSwitch(tr.tr("Enable browser extension companion"))
        self.cb_rpc_enabled.setChecked(bool(s.rpc_enabled))
        self.spin_rpc_port = QtWidgets.QSpinBox()
        self.spin_rpc_port.setRange(1024, 65535)
        self.spin_rpc_port.setValue(int(s.rpc_port or 16890))
        self.le_rpc_token = QtWidgets.QLineEdit(s.rpc_token or "")
        self.le_rpc_token.setReadOnly(True)
        btn_regen = QtWidgets.QPushButton(tr.tr("Regenerate"))
        btn_regen.setProperty("class", "subtle")
        btn_regen.clicked.connect(lambda: self.le_rpc_token.setText(generate_rpc_token()))
        f2 = QtWidgets.QFormLayout()
        htok = QtWidgets.QHBoxLayout()
        htok.addWidget(self.le_rpc_token, 1)
        htok.addWidget(btn_regen)
        wtok = QtWidgets.QWidget()
        wtok.setObjectName("ScrollContent")
        wtok.setLayout(htok)
        f2.addRow(tr.tr("Connection Port") + ":", self.spin_rpc_port)
        f2.addRow(tr.tr("Access Key") + ":", wtok)
        v2.addWidget(self.lbl_browsers)
        v2.addWidget(self.cb_native_host)
        v2.addWidget(btn_ext, 0, QtCore.Qt.AlignLeft)
        v2.addWidget(self.cb_rpc_enabled)
        v2.addLayout(f2)
        return self._wrap_page(tr.tr("Proxy & Network"), [c1, c2])

    def _page_advanced(self):
        self._advanced = AdvancedSettings(self)
        return self._advanced.page

    def _page_appearance(self):
        tr = self.tr
        c1, v1 = self._make_card(tr.tr("Theme"))
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(12)
        for idx, tid in enumerate(THEME_ORDER):
            meta = THEME_META[tid]
            is_light = THEMES[tid]["mode"] == "light"
            card = _ThemeCardButton(tid, tr.tr(meta["label"]), tr.tr(meta["desc"]), tr.tr("Light") if is_light else tr.tr("Dark"), is_light)
            card.clicked.connect(lambda _=False, t_id=tid: self.select_theme(t_id))
            self._theme_cards[tid] = card
            grid.addWidget(card, 0, idx)
        v1.addLayout(grid)
        return self._wrap_page(tr.tr("Appearance & Themes"), [c1])

    def select_theme(self, theme_id: str):
        self.selected_theme = resolve_theme_id(theme_id)
        apply_app_theme(self.selected_theme)
        self._sync_theme_cards()

    def _sync_theme_cards(self):
        for tid, card in self._theme_cards.items():
            card.set_selected(tid == self.selected_theme)

    def _refresh_theme_widgets(self):
        self._sync_theme_cards()

    def _choose_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, self.tr.tr("Select download folder"), self.le_dir.text())
        if d:
            self.le_dir.setText(d)

    def reject(self):
        apply_app_theme(self._orig_theme)
        super().reject()

    def accept(self):
        s = self.cfg.settings
        s.download_dir = self.le_dir.text().strip() or s.download_dir
        try:
            ensure_dir(s.download_dir)
        except Exception:
            pass
        new_lang = self.cb_lang.currentData() or s.language
        self._lang_changed = new_lang != s.language
        s.language = new_lang
        s.theme = self.selected_theme
        s.clipboard_watch = self.cb_clipboard.isChecked()
        s.notify = self.cb_notify.isChecked()
        s.concurrent_limit = self.spin_conc.value()
        s.max_connections = self.spin_max_conns.value()
        s.global_rate_limit_kbps = self.spin_global_rate.value()
        s.default_rate_limit_kbps = self.spin_rate.value()
        s.proxy_mode = self.cb_proxy_mode.currentData() or s.proxy_mode
        s.proxy_protocol = self.cb_protocol.currentData() or s.proxy_protocol
        s.proxy_host = self.le_host.text().strip()
        s.proxy_port = self.le_port.text().strip()
        self._advanced.apply()
        self._proxy_rules.apply()
        s.rpc_enabled = self.cb_rpc_enabled.isChecked()
        s.rpc_port = self.spin_rpc_port.value()
        if self.le_rpc_token.text().strip():
            s.rpc_token = self.le_rpc_token.text().strip()
        want_nh = self.cb_native_host.isChecked()
        if want_nh != self._native_host_initial:
            if want_nh:
                register_native_host()
            else:
                unregister_native_host()
        self.cfg.save()
        apply_app_theme(s.theme)
        super().accept()
