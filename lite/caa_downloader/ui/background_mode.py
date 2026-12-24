# -*- coding: utf-8 -*-
"""Life in the system tray: closing the main window hides it, only Exit ends the program. Also limits error pop-ups."""

import time
from typing import Dict, List, Optional

from PySide6 import QtCore, QtWidgets


class ErrorPopupGate:
    """At most `MAX_IN_WINDOW` error pop-ups per minute, and one per download; the others are only counted."""

    WINDOW_SEC = 60.0
    MAX_IN_WINDOW = 3

    def __init__(self):
        self._shown: List[float] = []
        self._per_key: Dict[str, float] = {}
        self.suppressed = 0

    def admit(self, key: str, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        self._shown = [t for t in self._shown if now - t < self.WINDOW_SEC]
        self._per_key = {k: t for k, t in self._per_key.items() if now - t < self.WINDOW_SEC}
        if key in self._per_key:
            return False
        self._per_key[key] = now
        if len(self._shown) >= self.MAX_IN_WINDOW:
            self.suppressed += 1
            return False
        self._shown.append(now)
        return True

    def take_suppressed(self) -> int:
        n, self.suppressed = self.suppressed, 0
        return n


class _ExitWatcher(QtCore.QObject):
    """The operating system or the Quit command of macOS ends the program: closing must not hide the window then."""

    def __init__(self, win):
        super().__init__(win)
        self._win = win

    def eventFilter(self, _obj, event):
        if event.type() == QtCore.QEvent.Quit:
            self._win._quitting = True
        return False


class BackgroundModeMixin:
    """Needs `cfg`, `tr`, `mgr` and a tray icon in `_tray`."""

    keep_in_tray = False  # the running application turns it on; a bare window is really closed
    _quitting = False
    _error_gate: Optional[ErrorPopupGate] = None

    def enable_background_mode(self, app: QtWidgets.QApplication):
        self.keep_in_tray = True
        self._exit_watcher = _ExitWatcher(self)
        app.installEventFilter(self._exit_watcher)
        app.commitDataRequest.connect(self._on_session_ending)
        app.aboutToQuit.connect(self._on_about_to_quit)

    def _on_session_ending(self, _manager=None):
        self._quitting = True
        self.mgr.flush_state()

    def _on_about_to_quit(self):
        if not getattr(self, "_closing", False):  # a hidden window gets no close event
            self._quitting = True
            self.close()

    def stays_in_tray(self) -> bool:
        tray = self._tray
        return bool(self.keep_in_tray and not self._quitting and tray is not None and tray.isVisible()
                    and QtWidgets.QSystemTrayIcon.isSystemTrayAvailable())

    def hide_to_tray(self):
        self.hide()
        if not self.cfg.settings.tray_hint_shown:
            self.cfg.settings.tray_hint_shown = True
            self.cfg.save()
            self._tray.showMessage(
                self.tr.tr("Still running"),
                self.tr.tr("Downloads continue in the background. To exit, right-click the tray icon and choose Exit."),
                QtWidgets.QSystemTrayIcon.Information, 5000)

    # ---------- errors ----------

    def admit_error_popup(self, task_id: str) -> bool:
        """False when this error must stay silent; what was left out is summed up a minute later."""
        if self._error_gate is None:
            self._error_gate = ErrorPopupGate()
        gate = self._error_gate
        ok = gate.admit(task_id)
        if gate.suppressed == 1 and not ok:
            QtCore.QTimer.singleShot(int(gate.WINDOW_SEC * 1000), self, self._sum_up_errors)
        return ok

    def _sum_up_errors(self):
        n = self._error_gate.take_suppressed()
        if n and self.cfg.settings.notify and not getattr(self, "_closing", False):
            self._tray.showMessage(self.tr.tr("Download error"), f"{self.tr.tr('More failed downloads')}: {n}",
                                   QtWidgets.QSystemTrayIcon.Information, 3000)
