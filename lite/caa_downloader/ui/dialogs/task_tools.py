# -*- coding: utf-8 -*-
"""Small dialogs and settings shared by both editions: rename / move, connection check, advanced settings."""

import os
import sys
import threading

from PySide6 import QtCore, QtWidgets

from caa_downloader.constants import APP_VERSION
from caa_downloader.core.error_help import explain_error
from caa_downloader.core.net_rules import pac_supported, parse_host_list
from caa_downloader.integrations import connection_doctor
from caa_downloader.storage.logger import set_logging_enabled
from caa_downloader.ui.accessibility import high_contrast, set_high_contrast
from caa_downloader.ui.theme import apply_app_theme, current_theme_id, current_tokens
from caa_downloader.ui.widgets.progress import set_reduce_motion
from caa_downloader.ui.widgets.toggle_switch import ToggleSwitch

USER_AGENTS = (
    ("Chrome (Windows)", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"),
    ("Edge (Windows)", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0"),
    ("Firefox (Windows)", "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0"),
    ("Safari (macOS)", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15"),
    ("Chrome (Android)", "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"),
)


def error_text(tr, task) -> str:
    """The error with a plain explanation and advice, in the user's language."""
    what, todo, _action = explain_error(task.error_message, task.error_code)
    if not what:
        return tr.tr(task.error_message or "Download failed")
    return f"{tr.tr(what)} {tr.tr(todo)}"


def make_selectable(label: QtWidgets.QLabel, tr, text_of) -> None:
    """Let the user select the text with the mouse; the context menu copies all of it, even the elided part."""
    label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
    label.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)

    def menu(pos):
        m = QtWidgets.QMenu(label)
        m.addAction(tr.tr("Copy"), lambda: QtWidgets.QApplication.clipboard().setText(text_of()))
        m.exec(label.mapToGlobal(pos))
        m.deleteLater()

    label.customContextMenuRequested.connect(menu)


def recent_folders_button(settings, tr, use_folder) -> QtWidgets.QPushButton:
    """Small menu with the last download folders; hidden while there are none."""
    b = QtWidgets.QPushButton("▾")
    b.setProperty("class", "subtle")
    b.setStyleSheet("QPushButton { padding: 0px; min-height: 0px; } QPushButton::menu-indicator { width: 0; image: none; }")
    b.setFixedSize(30, 36)
    b.setToolTip(tr.tr("Recent Folders"))
    menu = QtWidgets.QMenu(b)
    b.setMenu(menu)

    def fill():
        menu.clear()
        for d in settings.recent_dirs or []:
            if isinstance(d, str):
                menu.addAction(d.replace("&", "&&"), lambda p=d: use_folder(p))

    menu.aboutToShow.connect(fill)
    b.setVisible(bool(settings.recent_dirs))
    return b


class ConnectionsSpin(QtWidgets.QSpinBox):
    """Number of connections of one download; 0 uses the general setting."""

    def __init__(self, tr, value: int = 0, parent=None):
        super().__init__(parent)
        self.setRange(0, 32)
        self.setSpecialValueText(tr.tr("Default"))
        self.setValue(int(value or 0))
        self.setToolTip(tr.tr("More connections can be faster; some servers allow only a few."))


class RelocateDialog(QtWidgets.QDialog):
    """New name and folder for a download."""

    def __init__(self, task, tr, default_dir: str, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Rename or Move"))
        self.setMinimumWidth(520)
        path = task.filepath
        self.le_name = QtWidgets.QLineEdit(os.path.basename(path) if path else (task.title or ""))
        self.le_dir = QtWidgets.QLineEdit(os.path.dirname(path) if path else (task.save_dir or default_dir))
        for le in (self.le_name, self.le_dir):
            le.setLayoutDirection(QtCore.Qt.LeftToRight)
        browse = QtWidgets.QPushButton(tr.tr("Browse"))
        browse.setProperty("class", "subtle")
        browse.clicked.connect(self._browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.le_dir, 1)
        row.addWidget(browse)
        form = QtWidgets.QFormLayout(self)
        form.setContentsMargins(20, 18, 20, 16)
        form.setSpacing(12)
        form.addRow(tr.tr("File Name") + ":", self.le_name)
        form.addRow(tr.tr("Folder") + ":", row)
        ok = QtWidgets.QPushButton(tr.tr("Save"))
        ok.setProperty("class", "primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        cancel = QtWidgets.QPushButton(tr.tr("Cancel"))
        cancel.setProperty("class", "subtle")
        cancel.clicked.connect(self.reject)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        form.addRow(buttons)
        stem = os.path.splitext(self.le_name.text())[0]
        self.le_name.setSelection(0, len(stem))

    def _browse(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, self.tr.tr("Select download folder"), self.le_dir.text())
        if d:
            self.le_dir.setText(os.path.normpath(d))


class ConnectionDoctorDialog(QtWidgets.QDialog):
    """Shows every step between the browser extension and the application, and repairs what it can."""

    _sig_checked = QtCore.Signal(list)

    def __init__(self, cfg, tr, rpc_server, parent=None, *, checks_fn=None):
        super().__init__(parent)
        self.cfg, self.tr, self.rpc_server = cfg, tr, rpc_server
        self._checks_fn = checks_fn or (lambda: connection_doctor.run_checks(cfg.settings, rpc_server))
        self.checks = []
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Browser Connection Check"))
        self.setMinimumWidth(560)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)
        self.lbl = QtWidgets.QLabel()
        self.lbl.setWordWrap(True)
        self.lbl.setTextFormat(QtCore.Qt.RichText)
        self.lbl.setMinimumHeight(210)
        self.lbl.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeading)
        v.addWidget(self.lbl, 1)
        row = QtWidgets.QHBoxLayout()
        self.btn_copy = QtWidgets.QPushButton(tr.tr("Copy Report"))
        self.btn_check = QtWidgets.QPushButton(tr.tr("Check Again"))
        self.btn_repair = QtWidgets.QPushButton(tr.tr("Repair"))
        for b, cls, fn in ((self.btn_copy, "subtle", self._copy), (self.btn_check, "subtle", self.check),
                           (self.btn_repair, "primary", self._repair)):
            b.setProperty("class", cls)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.insertStretch(1)
        v.addLayout(row)
        self._sig_checked.connect(self._show)
        self.check()

    def check(self):
        self.lbl.setText(self.tr.tr("Checking..."))
        self.btn_check.setEnabled(False)
        self.btn_repair.setEnabled(False)

        def run():
            try:
                res = self._checks_fn()
            except Exception as e:
                res = [{"key": "error", "state": "fail", "title": str(e), "advice": "", "detail": ""}]
            try:
                self._sig_checked.emit(res)
            except RuntimeError:
                pass  # closed meanwhile

        threading.Thread(target=run, daemon=True, name="CAA-Doctor").start()

    def _show(self, checks: list):
        import html
        self.checks = checks
        t = current_tokens()
        style = {"ok": (t["success"], "✓"), "warn": (t["warning"], "!"), "fail": (t["danger"], "✕")}
        rows = []
        for c in checks:
            color, mark = style[c["state"]]
            line = f"<b style='color:{color}'>{mark}</b>&nbsp; <b>{html.escape(self.tr.tr(c['title']))}</b>"
            if c["detail"]:
                line += f" <span style='color:{t['muted']}'>({html.escape(c['detail'])})</span>"
            if c["advice"]:
                line += f"<br><span style='color:{t['muted']}'>{html.escape(self.tr.tr(c['advice']))}</span>"
            rows.append(f"<p style='margin:0 0 9px 0'>{line}</p>")
        self.lbl.setText("".join(rows))
        self.btn_check.setEnabled(True)
        self.btn_repair.setEnabled(any(c["state"] == "fail" for c in checks))

    def _repair(self):
        errors = connection_doctor.repair(self.cfg.settings, self.rpc_server)
        self.cfg.save()
        if errors:
            QtWidgets.QMessageBox.warning(self, self.tr.tr("Error"), "\n".join(errors))
        self.check()

    def _copy(self):
        QtWidgets.QApplication.clipboard().setText(connection_doctor.report_text(self.checks, APP_VERSION))


class AdvancedSettings:
    """The "Advanced" page of the settings dialog; `apply` stores the values."""

    def __init__(self, dialog, extra_cards=()):
        self.dialog, self.s, self.tr = dialog, dialog.cfg.settings, dialog.tr
        s, tr = self.s, self.tr.tr
        self._switches = {}

        files, vf = dialog._make_card(tr("Files"))
        if sys.platform == "win32":
            self._switch(vf, "mark_of_the_web", tr("Mark files as downloaded from the Internet (Windows checks them)"))
        self._switch(vf, "detect_html_pages", tr("Report an error when a web page arrives instead of the file"))
        self.cb_time = self._combo((("download", tr("Time of download")), ("server", tr("Time on the server"))),
                                   s.file_time_source)
        self.cb_dbl = self._combo((("default", tr("Default")), ("file", tr("Open the file")),
                                   ("folder", tr("Open the folder")), ("details", tr("Show details"))),
                                  s.double_click_action)
        form = QtWidgets.QFormLayout()
        form.addRow(tr("Date of finished files") + ":", self.cb_time)
        form.addRow(tr("Double click on a download") + ":", self.cb_dbl)
        vf.addLayout(form)

        stab, vs = dialog._make_card(tr("Unstable Connections"))
        self._switch(vs, "wait_for_network", tr("Wait for the network and continue instead of failing"))
        self.sp_stall = self._spin(0, 3600, s.stall_timeout_sec, " s", tr("Off"))
        self.sp_slow = self._spin(0, 100000, s.slow_speed_kbps, " KB/s", tr("Off"))
        form = QtWidgets.QFormLayout()
        form.addRow(tr("Reconnect after no data for") + ":", self.sp_stall)
        form.addRow(tr("Also reconnect when slower than") + ":", self.sp_slow)
        vs.addLayout(form)

        misc, vm = dialog._make_card(tr("Other"))
        self.le_ua = getattr(dialog, "le_user_agent", None)
        form = QtWidgets.QFormLayout()
        if self.le_ua is None:
            self.le_ua = QtWidgets.QLineEdit(s.user_agent)
            self.le_ua.setLayoutDirection(QtCore.Qt.LeftToRight)
            form.addRow(tr("User-Agent") + ":", self.le_ua)
        self.cb_ua = QtWidgets.QComboBox()
        self.cb_ua.addItem(tr("Choose..."), "")
        for name, ua in USER_AGENTS:
            self.cb_ua.addItem(name, ua)
        self.cb_ua.activated.connect(lambda i: self.cb_ua.itemData(i) and self.le_ua.setText(self.cb_ua.itemData(i)))
        form.addRow(tr("Ready-made User-Agent") + ":", self.cb_ua)
        vm.addLayout(form)
        self._switch(vm, "reduce_motion", tr("Reduce animations"))
        self._switch(vm, "high_contrast", tr("High contrast"))
        self._switch(vm, "logging_enabled", tr("Write a log file (needed for error reports)"))
        self.cards = [files, stab, *extra_cards, misc]
        self.page = dialog._wrap_page(tr("Advanced"), self.cards)

    def _switch(self, layout, name: str, text: str):
        w = ToggleSwitch(text)
        w.setChecked(bool(getattr(self.s, name)))
        self._switches[name] = w
        layout.addWidget(w)

    @staticmethod
    def _combo(items, value):
        w = QtWidgets.QComboBox()
        for data, text in items:
            w.addItem(text, data)
        w.setCurrentIndex(max(0, w.findData(value)))
        return w

    @staticmethod
    def _spin(low, high, value, suffix, zero_text):
        w = QtWidgets.QSpinBox()
        w.setRange(low, high)
        w.setSuffix(suffix)
        w.setSpecialValueText(zero_text)
        w.setValue(int(value or 0))
        return w

    def apply(self):
        s = self.s
        for name, w in self._switches.items():
            setattr(s, name, w.isChecked())
        s.file_time_source = self.cb_time.currentData()
        s.double_click_action = self.cb_dbl.currentData()
        s.stall_timeout_sec = self.sp_stall.value() and max(10, self.sp_stall.value())
        s.slow_speed_kbps = self.sp_slow.value()
        s.user_agent = self.le_ua.text().strip() or s.user_agent
        set_logging_enabled(s.logging_enabled)
        set_reduce_motion(s.reduce_motion)
        if s.high_contrast != high_contrast():
            set_high_contrast(s.high_contrast)
            apply_app_theme(current_theme_id(), force=True)


class ProxyRules:
    """"No proxy" list and proxy script fields below the proxy form."""

    def __init__(self, form: QtWidgets.QFormLayout, mode_combo: QtWidgets.QComboBox, settings, tr):
        self.s = settings
        if pac_supported() or settings.proxy_mode == "pac":
            mode_combo.addItem(tr.tr("Automatic script (PAC)"), "pac")
            if settings.proxy_mode == "pac":
                mode_combo.setCurrentIndex(mode_combo.findData("pac"))
        self.le_pac = QtWidgets.QLineEdit(settings.proxy_pac_url)
        self.le_pac.setPlaceholderText("http://proxy.example/proxy.pac")
        self.te_no_proxy = QtWidgets.QPlainTextEdit("\n".join(settings.no_proxy_hosts))
        self.te_no_proxy.setPlaceholderText("*.example.com\n192.168.0.0/16\n<local>")
        self.te_no_proxy.setFixedHeight(76)
        for w in (self.le_pac, self.te_no_proxy):
            w.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.lbl_pac = QtWidgets.QLabel(tr.tr("Script address") + ":")
        form.addRow(self.lbl_pac, self.le_pac)
        form.addRow(tr.tr("Without proxy") + ":", self.te_no_proxy)

        def sync(_index=0):
            on = mode_combo.currentData() == "pac"
            self.lbl_pac.setVisible(on)
            self.le_pac.setVisible(on)

        mode_combo.currentIndexChanged.connect(sync)
        sync()

    def apply(self):
        self.s.proxy_pac_url = self.le_pac.text().strip()
        self.s.no_proxy_hosts = parse_host_list(self.te_no_proxy.toPlainText())
