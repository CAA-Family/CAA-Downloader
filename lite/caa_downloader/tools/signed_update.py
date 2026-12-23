# -*- coding: utf-8 -*-
"""
Download an installer of this application only if the developer signed it.

A release contains `update.json` (version, file names, SHA-256) and `update.json.sig` (Ed25519). The public key is
part of the application, so somebody who can change the release page still cannot make the application install a file.
"""

import base64
import hashlib
import json
import os
import re
import sys
import threading
import urllib.request
from typing import Callable, Dict, Optional
from urllib.parse import urlsplit

from PySide6 import QtCore

from caa_downloader.constants import APP_NAME, APP_VERSION, UPDATE_EDITION, UPDATE_PUBLIC_KEY
from caa_downloader.storage.logger import get_logger
from caa_downloader.tools.ed25519 import verify
from caa_downloader.tools.updater import GITHUB_RELEASES_API, check_github_release, parse_version_tuple

log = get_logger("tools.signed_update")

MANIFEST, SIGNATURE = "update.json", "update.json.sig"
MAX_INSTALLER = 1024 * 1024 * 1024
_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.exe")


class UpdateError(Exception):
    pass


def supported() -> bool:
    """Only the installed Windows program can update itself, and only after the developer has set a public key."""
    return sys.platform == "win32" and bool(UPDATE_PUBLIC_KEY) and bool(getattr(sys, "frozen", False))


def read_manifest(data: bytes, signature: str, public_key: str) -> dict:
    """The verified content of `update.json`."""
    try:
        ok = verify(base64.b64decode(public_key, validate=True), data, base64.b64decode(signature.strip(), validate=True))
    except ValueError:
        ok = False
    if not ok:
        raise UpdateError("The signature of the update is not valid")
    try:
        info = json.loads(data.decode("utf-8"))
        files = info["files"]
        version = str(info["version"])
        if not isinstance(files, dict) or not re.fullmatch(r"\d+(\.\d+){1,3}", version):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise UpdateError("The description of the update is damaged") from None
    return {"version": version, "files": files}


def _open(url: str, proxy: Optional[str], trust_env: bool, timeout: float = 20.0):
    if urlsplit(url).scheme != "https" and urlsplit(url).hostname != "127.0.0.1":
        raise UpdateError("The update is not offered over a secure connection")
    if proxy and proxy.startswith("socks"):
        raise UpdateError("Updates cannot be loaded through a SOCKS proxy")
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else (
        [] if trust_env else [urllib.request.ProxyHandler({})])
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
    return urllib.request.build_opener(*handlers).open(req, timeout=timeout)


def fetch_installer(assets: Dict[str, str], wanted_version: str, folder: str, *, proxy: Optional[str] = None,
                    trust_env: bool = True, public_key: str = UPDATE_PUBLIC_KEY, edition: str = UPDATE_EDITION,
                    cancel: Optional[threading.Event] = None, on_progress: Callable[[int], None] = lambda p: None) -> str:
    """Path of the verified installer. `assets` maps file names of the release to addresses."""
    if MANIFEST not in assets or SIGNATURE not in assets:
        raise UpdateError("This version is not signed")
    with _open(assets[MANIFEST], proxy, trust_env) as r:
        data = r.read(256 * 1024)
    with _open(assets[SIGNATURE], proxy, trust_env) as r:
        signature = r.read(1024).decode("ascii", "replace")
    info = read_manifest(data, signature, public_key)
    # An old but correctly signed release must not be offered as the new one
    if parse_version_tuple(info["version"]) != parse_version_tuple(wanted_version):
        raise UpdateError("The signed update is for another version")
    entry = info["files"].get(f"windows-{edition}")
    if not isinstance(entry, dict):
        raise UpdateError("There is no installer for this edition")
    name, digest = str(entry.get("name") or ""), str(entry.get("sha256") or "").lower()
    if not _NAME_RE.fullmatch(name) or not re.fullmatch(r"[0-9a-f]{64}", digest) or name not in assets:
        raise UpdateError("The description of the update is damaged")

    os.makedirs(folder, exist_ok=True)
    path, tmp = os.path.join(folder, name), os.path.join(folder, name + ".download")
    h, done = hashlib.sha256(), 0
    try:
        with _open(assets[name], proxy, trust_env) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                if cancel is not None and cancel.is_set():
                    raise UpdateError("Canceled")
                buf = r.read(256 * 1024)
                if not buf:
                    break
                done += len(buf)
                if done > MAX_INSTALLER:
                    raise UpdateError("The update is too large")
                h.update(buf)
                f.write(buf)
                if total > 0:
                    on_progress(min(99, done * 100 // total))
        if h.hexdigest() != digest:
            raise UpdateError("The downloaded update is damaged or was changed")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


class SignedUpdateWorker(QtCore.QThread):
    sig_progress = QtCore.Signal(int)
    sig_done = QtCore.Signal(str, str)  # installer, error

    def __init__(self, version: str, folder: str, *, assets: Optional[Dict[str, str]] = None,
                 proxy: Optional[str] = None, trust_env: bool = True, parent=None):
        """Without `assets` the release with the tag v`version` is looked up (used for going back)."""
        super().__init__(parent)
        self._args = (version, folder, assets, proxy, trust_env)
        self.cancel = threading.Event()

    def run(self):
        version, folder, assets, proxy, trust_env = self._args
        try:
            if assets is None:
                api = GITHUB_RELEASES_API.rsplit("/", 1)[0] + f"/tags/v{version}"
                info = check_github_release(proxy=proxy, trust_env=trust_env, api_url=api)
                if not info.ok:
                    raise UpdateError(info.error or "This version was not found")
                assets = info.assets
            path = fetch_installer(assets, version, folder, proxy=proxy, trust_env=trust_env, cancel=self.cancel,
                                   on_progress=self.sig_progress.emit)
            self.sig_done.emit(path, "")
        except Exception as e:
            log.warning("Update not installed: %s", e)
            self.sig_done.emit("", str(e) or type(e).__name__)
