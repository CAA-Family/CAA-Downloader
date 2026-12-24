# -*- coding: utf-8 -*-
"""Application bootstrap for CAA Downloader Lite with Single-Instance IPC & background tray mode."""

import faulthandler
import hashlib
import hmac
import json
import os
import secrets
import socket
import sys
import tempfile
import threading
import traceback
from typing import Optional

from caa_downloader.constants import APP_NAME, APP_ORG, APP_VERSION
from caa_downloader.paths import ensure_dir, platform_config_dir
from caa_downloader.storage.logger import get_logger, setup_logging

log = get_logger("app")
_CRASH_LOG_FH = None
_SINGLE_INSTANCE_KEY = "CAA_Downloader_Lite_SingleInstance_v1"


def _ipc_meta_path(key: str = _SINGLE_INSTANCE_KEY) -> str:
    digest = hashlib.sha256((key or _SINGLE_INSTANCE_KEY).encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), f"caa_lite_ipc_{digest}.json")


def _notify_existing_instance(payload: str = "SHOW", key: str = _SINGLE_INSTANCE_KEY) -> bool:
    meta_path = _ipc_meta_path(key)
    if not os.path.isfile(meta_path):
        return False
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        port = int(meta.get("port") or 0)
        token = str(meta.get("token") or "")
        if port <= 0 or not token:
            return False
        with socket.create_connection(("127.0.0.1", port), timeout=1.2) as conn:
            conn.settimeout(2.0)
            frame = (json.dumps({"token": token, "payload": payload}) + "\n").encode("utf-8")
            conn.sendall(frame)
            return conn.recv(32).startswith(b"OK")
    except Exception:
        return False


def _make_single_instance_server_cls():
    from PySide6 import QtCore, QtWidgets

    class _SingleInstanceServer(QtCore.QObject):
        sig_payload = QtCore.Signal(str)

        def __init__(self, win: QtWidgets.QWidget, key: str = _SINGLE_INSTANCE_KEY):
            super().__init__(win)
            self._win = win
            self._meta_path = _ipc_meta_path(key)
            self._token = secrets.token_hex(16)
            self._stop = threading.Event()
            self._sock: Optional[socket.socket] = None
            self._thread: Optional[threading.Thread] = None
            self.sig_payload.connect(self._on_payload)

        def start(self) -> bool:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    try:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    except OSError:
                        pass
                s.bind(("127.0.0.1", 0))
                s.listen(4)
                s.settimeout(0.4)
                self._sock = s
                port = int(s.getsockname()[1])
                tmp = self._meta_path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"port": port, "token": self._token, "pid": os.getpid()}, f)
                os.replace(tmp, self._meta_path)
                self._thread = threading.Thread(target=self._serve_loop, daemon=True)
                self._thread.start()
                return True
            except Exception:
                return False

        def _serve_loop(self):
            sock = self._sock
            while not self._stop.is_set() and sock is not None:
                try:
                    conn, _addr = sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    conn.settimeout(2.0)
                    buf = b""
                    while b"\n" not in buf and len(buf) < 65536:
                        chunk = conn.recv(8192)
                        if not chunk:
                            break
                        buf += chunk
                    raw = buf.split(b"\n", 1)[0].decode("utf-8", errors="ignore").strip()
                    obj = json.loads(raw) if raw else {}
                    if isinstance(obj, dict) and hmac.compare_digest(self._token, str(obj.get("token") or "")):
                        conn.sendall(b"OK\n")
                        self.sig_payload.emit(str(obj.get("payload") or "SHOW"))
                except Exception:
                    pass
                finally:
                    try:
                        conn.close()
                    except Exception:
                        pass

        def _on_payload(self, msg: str):
            if (msg or "").startswith("CLI "):
                from caa_downloader.integrations.cli import apply_request, decode_request
                req = decode_request(msg)
                if req is not None:
                    apply_request(self._win, req)
            elif (msg or "").strip() == "SHOW":
                self._win.showNormal()
                self._win.raise_()
                self._win.activateWindow()

        def close(self):
            self._stop.set()
            sock = self._sock
            self._sock = None
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            if self._thread is not None and self._thread.is_alive():
                self._thread.join(timeout=1.0)
            try:
                if os.path.isfile(self._meta_path):
                    os.remove(self._meta_path)
            except OSError:
                pass

    return _SingleInstanceServer


def __getattr__(name: str):
    if name == "_SingleInstanceServer":
        cls = _make_single_instance_server_cls()
        globals()["_SingleInstanceServer"] = cls
        return cls
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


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
        from caa_downloader.integrations.native_host import register_native_host
        from caa_downloader.storage.config import ConfigManager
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
        from caa_downloader.integrations.native_host import unregister_native_host
        unregister_native_host()
        return 0
    return None


def main() -> int:
    args = sys.argv[1:]
    if "--version" in args or "-V" in args:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    if "--native-host" in args:
        from caa_downloader.integrations.native_host import run_native_host_stdio
        return run_native_host_stdio()
    setup_rc = _handle_setup_flags(args)
    if setup_rc is not None:
        return setup_rc

    from caa_downloader.integrations.cli import apply_request, encode_request, is_cli_call, parse_cli
    cli_req = None
    if is_cli_call(args):
        cli_req, cli_err = parse_cli(args)
        if cli_err:
            print(f"{APP_NAME}: {cli_err}", file=sys.stderr or open(os.devnull, "w"))
            return 2
    start_bg = cli_req is not None or any(a in args for a in ("--background", "--minimized", "--tray"))
    payload = encode_request(cli_req) if cli_req is not None else ("BACKGROUND" if start_bg else "SHOW")
    if _notify_existing_instance(payload=payload):
        return 0

    from PySide6 import QtCore, QtWidgets
    from caa_downloader.i18n import Translations
    from caa_downloader.storage.config import ConfigManager
    from caa_downloader.ui.dialogs.startup import LanguageDialog
    from caa_downloader.ui.main_window import MainWindow
    from caa_downloader.ui import accessibility
    from caa_downloader.ui.theme import apply_app_theme
    from caa_downloader.ui.update_flow import remember_version

    setup_logging()
    enable_crash_handler()
    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORG)

    cfg = ConfigManager()
    remember_version(cfg)
    accessibility.install(app)
    accessibility.set_high_contrast(cfg.settings.high_contrast)
    apply_app_theme(cfg.settings.theme)

    if cfg.first_run:
        ld = LanguageDialog(Translations("en"))
        if ld.exec():
            cfg.settings.language = ld.get_lang()
            cfg.save()

    if cfg.settings.language == "fa":
        app.setLayoutDirection(QtCore.Qt.RightToLeft)

    win = MainWindow(cfg, cfg.settings.language)
    win._instance_server = _make_single_instance_server_cls()(win)
    win._instance_server.start()
    win.enable_background_mode(app)
    tray_ok = QtWidgets.QSystemTrayIcon.isSystemTrayAvailable() or sys.platform == "win32"
    if not start_bg or not tray_ok:  # started by hand, or there is no tray to open it from
        win.show()
    if cli_req is not None:
        QtCore.QTimer.singleShot(200, lambda: apply_request(win, cli_req))
    return app.exec()
