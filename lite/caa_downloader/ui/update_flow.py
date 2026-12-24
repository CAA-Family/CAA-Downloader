# -*- coding: utf-8 -*-
"""Questions and progress around updates; part of both main windows."""

import os
import shutil

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import APP_VERSION
from caa_downloader.tools import signed_update
from caa_downloader.tools.updater import UpdateCheckWorker, parse_version_tuple


def _updates_dir(cfg) -> str:
    return os.path.join(cfg.base_dir, "updates")


def remember_version(cfg) -> None:
    """Called at the start: notes which version ran before this one, so that the user can go back to it."""
    s = cfg.settings
    if s.last_version != APP_VERSION:
        if s.last_version:
            s.previous_version = s.last_version
        s.last_version = APP_VERSION
        cfg.save()
        # the installer that was just used is not needed any more
        shutil.rmtree(_updates_dir(cfg), ignore_errors=True)


class UpdateFlowMixin:
    """Needs `cfg`, `tr`, `mgr`, `_notify` and `quit_application`."""

    _update_worker = None

    def _updates_dir(self) -> str:
        return _updates_dir(self.cfg)

    def check_for_updates(self, *, manual: bool = True):
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        proxy, trust_env = self.mgr._resolve_proxy()
        w = UpdateCheckWorker(proxy=proxy or None, trust_env=trust_env, manual=manual, parent=self)
        self._update_worker = w
        w.sig_result.connect(lambda info: self._on_update_info(info, manual))
        w.finished.connect(lambda: self._forget_update_worker(w))
        w.start()

    def _forget_update_worker(self, w):
        if self._update_worker is w:
            self._update_worker = None
        w.deleteLater()  # only after it has finished: Qt aborts the program when a running thread is deleted

    def _on_update_info(self, info, manual: bool):
        if getattr(self, "_closing", False):
            return
        tr = self.tr.tr
        if not info.ok or not info.update_available:
            if manual:
                text = tr("You are up to date.") if info.ok else tr("Could not check for updates.")
                QtWidgets.QMessageBox.information(self, tr("Check for Updates"), text)
            return
        if not manual and not self.isVisible():
            self._notify(tr("Update available"), f"v{info.latest_version}")
            return
        text = f"{tr('A newer version is available')}: v{info.latest_version}\n\n"
        if signed_update.supported() and signed_update.SIGNATURE in info.assets:
            if QtWidgets.QMessageBox.question(
                    self, tr("Update available"), text + tr("Download it, check its signature and install it now?")
            ) == QtWidgets.QMessageBox.Yes:
                self.install_version(info.latest_version, info.assets, info.release_url)
        elif QtWidgets.QMessageBox.question(self, tr("Update available"), text + tr("Open download page?")) \
                == QtWidgets.QMessageBox.Yes:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(info.release_url))

    def can_go_back(self) -> bool:
        prev = self.cfg.settings.previous_version
        return bool(prev) and signed_update.supported() and parse_version_tuple(prev) < parse_version_tuple(APP_VERSION)

    def go_back_a_version(self):
        prev, tr = self.cfg.settings.previous_version, self.tr.tr
        if QtWidgets.QMessageBox.question(
                self, tr("Go Back to the Previous Version"),
                f"{tr('Install the previous version again?')}\nv{APP_VERSION} → v{prev}") == QtWidgets.QMessageBox.Yes:
            self.install_version(prev, None, "")

    def install_version(self, version: str, assets, page: str):
        tr = self.tr.tr
        proxy, trust_env = self.mgr._resolve_proxy()
        dlg = QtWidgets.QProgressDialog(tr("Downloading the update..."), tr("Cancel"), 0, 100, self)
        dlg.setWindowTitle(tr("Update available"))
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        w = signed_update.SignedUpdateWorker(version, self._updates_dir(), assets=assets, proxy=proxy or None,
                                             trust_env=trust_env, parent=self)
        self._update_worker = w

        def done(path: str, error: str):
            canceled = w.cancel.is_set()
            dlg.deleteLater()
            if canceled:
                return
            if error:
                box = QtWidgets.QMessageBox.warning if not page else QtWidgets.QMessageBox.question
                text = f"{tr('The update was not installed')}: {tr(error)}"
                if not page:
                    box(self, tr("Error"), text)
                elif box(self, tr("Error"), f"{text}\n\n{tr('Open download page?')}") == QtWidgets.QMessageBox.Yes:
                    QtGui.QDesktopServices.openUrl(QtCore.QUrl(page))
                return
            self._start_installer(path)

        w.sig_progress.connect(dlg.setValue)
        w.sig_done.connect(done)
        w.finished.connect(lambda: self._forget_update_worker(w))
        dlg.canceled.connect(w.cancel.set)
        w.start()

    def _start_installer(self, path: str):
        os.startfile(path)  # the installer has its own window and asks before it changes anything
        self.quit_application()
