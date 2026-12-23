# -*- coding: utf-8 -*-
"""
Local Secure HTTP RPC Server (`127.0.0.1`) for Browser Extension Integration (Chrome/Edge MV3 & Firefox).

Security hardening:
- Binds strictly to loopback `127.0.0.1` (never exposed to LAN/WAN).
- Requires constant-time verified `X-CAA-Token` (or `Authorization: Bearer <token>`) on `POST /api/download`.
- Rejects cross-origin requests from arbitrary web origins (permits only browser extension origins or no Origin).
- Validates URL scheme (`http://`, `https://`) and caps request payload at 256 KB.
- NEVER logs `rpc_token` or `cookies` to `caa.log`.
"""

import hmac
import http.server
import json
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from PySide6 import QtCore

from caa_downloader.constants import APP_NAME, APP_VERSION
from caa_downloader.storage.logger import get_logger
from caa_downloader.utils import looks_like_url

log = get_logger("integrations.rpc_server")

DEFAULT_RPC_PORT = 16890
MAX_RPC_BODY_BYTES = 256 * 1024
_ALLOWED_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://", "extension://", "safari-web-extension://")


def _host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def generate_rpc_token() -> str:
    """Generate a cryptographically secure URL-safe random token for local RPC auth."""
    return secrets.token_urlsafe(24)


def _is_allowed_origin(origin: str) -> bool:
    if not origin:
        return True
    low = origin.strip().lower()
    return low.startswith(_ALLOWED_ORIGIN_PREFIXES)


def _extract_token(headers) -> str:
    tok = (headers.get("X-CAA-Token") or "").strip()
    if tok:
        return tok
    auth = (headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


class _ThreadingRpcServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    # On Windows, SO_REUSEADDR allows another process to hijack the same port; enforce exclusive bind!
    allow_reuse_address = (sys.platform != "win32")
    daemon_threads = True

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        super().server_bind()


class LocalRpcServer(QtCore.QObject):
    """Lightweight loopback-only HTTP RPC server emitting Qt signals to MainWindow."""

    sig_download_request = QtCore.Signal(dict)  # {url, filename, referer, cookies, user_agent, silent}
    sig_batch_request = QtCore.Signal(dict)     # {items: [{url, filename, referer, cookies}], referer, user_agent}
    sig_task_action = QtCore.Signal(str, str)   # task_id, action ('pause' | 'resume')

    def __init__(
        self,
        port: int = DEFAULT_RPC_PORT,
        token: str = "",
        parent=None,
        config_provider=None,
        status_provider=None,
    ):
        super().__init__(parent)
        self.port = max(1024, min(65535, int(port or DEFAULT_RPC_PORT)))
        self.token = (token or "").strip() or generate_rpc_token()
        self._config_provider = config_provider
        self._status_provider = status_provider
        self._httpd: Optional[_ThreadingRpcServer] = None
        self._thread: Optional[threading.Thread] = None
        self._bound_port: int = 0
        self.last_extension_contact: Optional[Dict[str, Any]] = None  # {"time", "version"}; memory only

    @property
    def is_running(self) -> bool:
        return self._httpd is not None and self._thread is not None and self._thread.is_alive()

    @property
    def bound_port(self) -> int:
        return self._bound_port

    def _note_client(self, header: str):
        m = re.fullmatch(r"ext/([0-9.]{1,20})", header or "")
        if m:
            self.last_extension_contact = {"time": time.time(), "version": m.group(1)}

    def _verify_token(self, provided: str) -> bool:
        if not self.token or not provided:
            return False
        return hmac.compare_digest(self.token.encode("utf-8"), provided.encode("utf-8"))

    def start(self, port: Optional[int] = None, token: Optional[str] = None) -> bool:
        self.stop()
        if port is not None:
            self.port = max(0, min(65535, int(port)))
        if token is not None and token.strip():
            self.token = token.strip()

        owner = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            timeout = 5.0

            def log_message(self, _fmt, *_args):
                pass  # Never log headers/tokens/URLs to stderr

            def _send_json(self, status: int, body: Dict[str, Any], origin: str = ""):
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                if origin and _is_allowed_origin(origin):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-CAA-Token, X-CAA-Client, Authorization")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.end_headers()
                self.wfile.write(raw)

            def do_OPTIONS(self):
                origin = self.headers.get("Origin") or ""
                if not _is_allowed_origin(origin):
                    self._send_json(403, {"ok": False, "error": "Origin not allowed"})
                    return
                self.send_response(204)
                if origin:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-CAA-Token, X-CAA-Client, Authorization")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.end_headers()

            def do_GET(self):
                origin = self.headers.get("Origin") or ""
                if not _is_allowed_origin(origin):
                    self._send_json(403, {"ok": False, "error": "Origin not allowed"})
                    return
                path = self.path.split("?", 1)[0].rstrip("/")
                if path in ("/api/ping", "/ping"):
                    auth_ok = owner._verify_token(_extract_token(self.headers))
                    if auth_ok:
                        owner._note_client(self.headers.get("X-CAA-Client") or "")
                    self._send_json(
                        200,
                        {"ok": True, "app": APP_NAME, "version": APP_VERSION, "auth": auth_ok},
                        origin=origin,
                    )
                    return
                if path in ("/api/config", "/config"):
                    if not owner._verify_token(_extract_token(self.headers)):
                        self._send_json(401, {"ok": False, "error": "Unauthorized"}, origin=origin)
                        return
                    extra = owner._config_provider() if callable(owner._config_provider) else {}
                    body = {"ok": True, "exceptions": list(extra.get("exceptions") or [])}
                    self._send_json(200, body, origin=origin)
                    return
                if path in ("/api/tasks", "/tasks"):
                    if not owner._verify_token(_extract_token(self.headers)):
                        self._send_json(401, {"ok": False, "error": "Unauthorized"}, origin=origin)
                        return
                    snap = owner._status_provider() if callable(owner._status_provider) else {}
                    body = {
                        "ok": True,
                        "total_speed": float(snap.get("total_speed") or 0.0),
                        "active_count": int(snap.get("active_count") or 0),
                        "tasks": list(snap.get("tasks") or []),
                    }
                    self._send_json(200, body, origin=origin)
                    return
                self._send_json(404, {"ok": False, "error": "Not found"}, origin=origin)

            def _read_json_body(self, origin: str, *, allow_empty: bool = False):
                cl_raw = (self.headers.get("Content-Length") or "0").strip()
                if not cl_raw.isdigit():
                    self._send_json(400, {"ok": False, "error": "Invalid Content-Length"}, origin=origin)
                    return None
                cl = int(cl_raw)
                if cl == 0 and allow_empty:
                    return {}
                if cl <= 0 or cl > MAX_RPC_BODY_BYTES:
                    self._send_json(
                        413 if cl > MAX_RPC_BODY_BYTES else 400,
                        {"ok": False, "error": "Invalid payload size"},
                        origin=origin,
                    )
                    return None
                try:
                    raw_body = self.rfile.read(cl)
                    data = json.loads(raw_body.decode("utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("Payload must be a JSON object")
                    return data
                except Exception:
                    self._send_json(400, {"ok": False, "error": "Malformed JSON"}, origin=origin)
                    return None

            def do_POST(self):
                origin = self.headers.get("Origin") or ""
                if not _is_allowed_origin(origin):
                    self._send_json(403, {"ok": False, "error": "Origin not allowed"})
                    return
                path = self.path.split("?", 1)[0].rstrip("/")

                # Pause/Resume single task: POST /api/tasks/<task_id>/pause|resume
                task_action = None
                if path.startswith("/api/tasks/"):
                    parts = [p for p in path.split("/") if p]
                    if len(parts) == 4 and parts[3] in ("pause", "resume"):
                        task_action = (parts[2], parts[3])

                if (
                    path not in ("/api/download", "/download", "/api/batch")
                    and task_action is None
                ):
                    self._send_json(404, {"ok": False, "error": "Not found"}, origin=origin)
                    return
                if not owner._verify_token(_extract_token(self.headers)):
                    self._send_json(401, {"ok": False, "error": "Unauthorized"}, origin=origin)
                    return

                if task_action is not None:
                    tid, act = task_action
                    try:
                        owner.sig_task_action.emit(tid, act)
                    except RuntimeError:
                        self._send_json(503, {"ok": False, "error": "Server shutting down"}, origin=origin)
                        return
                    self._send_json(200, {"ok": True, "task_id": tid, "action": act}, origin=origin)
                    return


                if path == "/api/batch":
                    data = self._read_json_body(origin, allow_empty=False)
                    if data is None:
                        return
                    raw_items = data.get("items")
                    if not isinstance(raw_items, list) or not raw_items:
                        self._send_json(400, {"ok": False, "error": "Empty batch items"}, origin=origin)
                        return
                    referer = str(data.get("referer") or "").strip()[:2048]
                    cookie_sets = data.get("cookie_sets")
                    cookie_sets = cookie_sets if isinstance(cookie_sets, list) else []
                    # Older extensions send only the page's cookies: they belong to the page's own host
                    page_cookies = str(data.get("cookies") or "").strip()[:16384]
                    first = raw_items[0].get("url") if isinstance(raw_items[0], dict) else raw_items[0]
                    page_host = _host_of(referer or str(first or ""))
                    valid_items = []
                    seen_u = set()
                    for it in raw_items[:500]:
                        if isinstance(it, str):
                            u = it.strip()
                            fn = ""
                            iref = ""
                        elif isinstance(it, dict):
                            u = str(it.get("url") or "").strip()
                            fn = str(it.get("filename") or "").strip()[:240]
                            iref = str(it.get("referer") or "").strip()[:2048]
                        else:
                            continue
                        if not u or u in seen_u or not looks_like_url(u) or not u.lower().startswith(("http://", "https://")):
                            continue
                        seen_u.add(u)
                        idx = it.get("cookie_set") if isinstance(it, dict) else None
                        if type(idx) is int and 0 <= idx < len(cookie_sets):
                            cookies = str(cookie_sets[idx] or "").strip()[:16384]
                        else:
                            cookies = page_cookies if page_host and _host_of(u) == page_host else ""
                        valid_items.append({"url": u, "filename": fn, "referer": iref, "cookies": cookies})
                    if not valid_items:
                        self._send_json(400, {"ok": False, "error": "No valid URLs in batch"}, origin=origin)
                        return
                    req = {
                        "items": valid_items,
                        "referer": referer,
                        "user_agent": str(data.get("user_agent") or "").strip()[:512],
                    }
                    try:
                        owner.sig_batch_request.emit(req)
                    except RuntimeError:
                        self._send_json(503, {"ok": False, "error": "Server shutting down"}, origin=origin)
                        return
                    self._send_json(200, {"ok": True, "accepted": True, "count": len(valid_items)}, origin=origin)
                    return

                data = self._read_json_body(origin, allow_empty=False)
                if data is None:
                    return

                url = str(data.get("url") or "").strip()
                if not url or not looks_like_url(url) or not url.lower().startswith(
                    ("http://", "https://")
                ):
                    self._send_json(400, {"ok": False, "error": "Invalid download URL"}, origin=origin)
                    return

                req = {
                    "url": url,
                    "filename": str(data.get("filename") or "").strip()[:240],
                    "referer": str(data.get("referer") or "").strip()[:2048],
                    "cookies": str(data.get("cookies") or "").strip()[:16384],
                    "user_agent": str(data.get("user_agent") or "").strip()[:512],
                    "silent": bool(data.get("silent", False)),
                }
                try:
                    owner.sig_download_request.emit(req)
                except RuntimeError:
                    self._send_json(503, {"ok": False, "error": "Server shutting down"}, origin=origin)
                    return
                self._send_json(200, {"ok": True, "accepted": True}, origin=origin)

        try:
            self._httpd = _ThreadingRpcServer(("127.0.0.1", self.port), _Handler)
            self._bound_port = int(self._httpd.server_address[1])
            self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True, name="CAA-LocalRPC")
            self._thread.start()
            log.info("Local RPC server listening on 127.0.0.1:%d", self._bound_port)
            return True
        except OSError as e:
            log.warning("Could not start Local RPC server on 127.0.0.1:%d: %s", self.port, e)
            self._httpd = None
            self._bound_port = 0
            return False

    def stop(self):
        srv = self._httpd
        self._httpd = None
        self._bound_port = 0
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
