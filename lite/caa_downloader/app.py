# -*- coding: utf-8 -*-
"""Application bootstrap for CAA Downloader Lite."""

import faulthandler
import os
import sys
import traceback
from typing import Optional

from PySide6 import QtCore, QtWidgets

from caa_downloader.constants import APP_NAME, APP_ORG
from caa_downloader.i18n import Translations
from caa_downloader.integrations.native_host import register_native_host, run_native_host_stdio, unregister_native_host
from caa_downloader.paths import ensure_dir, platform_config_dir
from caa_downloader.storage.config import ConfigManager
from caa_downloader.storage.logger import get_logger, setup_logging
from caa_downloader.ui.dialogs.startup import LanguageDialog
from caa_downloader.ui.main_window import MainWindow
from caa_downloader.ui.theme import apply_app_theme

log = get_logger("app")
_CRASH_LOG_FH = None


def enable_crash_handler(base_dir: Optional[str] = None) -> str:
    global _CRASH_LOG_FH
    root = base_dir or platform_config_dir()
    log_dir = os.path.join(root, "logs")
    ensure_dir(log_dir)
    crash_path = os.path.join(log_dir, "crash.log")
    try:
        if _CRASH_LOG_FH is not None:
            try:
                _CRASH_LOG_FH.close()
            except Exception:
                pass
        _CRASH_LOG_FH = open(crash_path, "a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_CRASH_LOG_FH, all_threads=True)
    except Exception:
        pass
    prev_hook = sys.excepthook

    def _excepthook(etype, value, tb):
        try:
            with open(crash_path, "a", encoding="utf-8") as f:
                f.write("\n=== Unhandled Exception ===\n")
                traceback.print_exception(etype, value, tb, file=f)
        except Exception:
            pass
        if prev_hook:
            prev_hook(etype, value, tb)

    sys.excepthook = _excepthook
    return crash_path


def _handle_setup_flags(argv) -> Optional[int]:
    if "--setup-install" in argv:
        cfg = ConfigManager()
        for a in argv:
            if a.startswith("--lang="):
                lang = a.split("=", 1)[1].strip().lower()
                if lang in ("en", "fa", "tr", "az"):
                    cfg.settings.language = lang
        cfg.save()
        cfg.close()
        if "--register-native-host" in argv:
            register_native_host()
        return 0
    if "--setup-uninstall" in argv:
        unregister_native_host()
        return 0
    return None


def main() -> int:
    if "--native-host" in sys.argv:
        return run_native_host_stdio()
    setup_rc = _handle_setup_flags(sys.argv[1:])
    if setup_rc is not None:
        return setup_rc

    setup_logging()
    enable_crash_handler()
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORG)

    cfg = ConfigManager()
    apply_app_theme(cfg.settings.theme)

    if cfg.first_run:
        ld = LanguageDialog(Translations("en"))
        if ld.exec():
            cfg.settings.language = ld.get_lang()
            cfg.save()

    if cfg.settings.language == "fa":
        app.setLayoutDirection(QtCore.Qt.RightToLeft)

    win = MainWindow(cfg, cfg.settings.language)
    if "--minimized" not in sys.argv:
        win.show()
    return app.exec()
