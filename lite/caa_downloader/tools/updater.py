# -*- coding: utf-8 -*-
"""
Non-blocking GitHub Releases Update Checker (pure stdlib + optional QThread wrapper).

Silent offline behavior: network failures, timeouts, or rate limits never raise or interrupt the user.
"""

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from PySide6 import QtCore

from caa_downloader.constants import APP_GITHUB_URL, APP_NAME, APP_VERSION
from caa_downloader.storage.logger import get_logger

log = get_logger("tools.updater")

GITHUB_RELEASES_API = "https://api.github.com/repos/CAA-Family/CAA-Downloader/releases/latest"
_VER_NUM_RE = re.compile(r"\d+")


@dataclass
class UpdateInfo:
    ok: bool
    update_available: bool = False
    current_version: str = APP_VERSION
    latest_version: str = ""
    release_url: str = APP_GITHUB_URL + "/releases"
    notes: str = ""
    error: str = ""
    assets: Dict[str, str] = field(default_factory=dict)  # file name -> address


def parse_version_tuple(version_str: str) -> Tuple[int, ...]:
    """Parse semantic version string like `'v2.3.1'` or `'2.3.0-beta.1'` into comparable integer tuple."""
    raw = (version_str or "").strip().lstrip("vV")
    core = raw.split("-", 1)[0].split("+", 1)[0]
    nums = [int(m) for m in _VER_NUM_RE.findall(core)]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    """Return True strictly when `latest` represents a higher release version than `current`."""
    if not (latest or "").strip():
        return False
    return parse_version_tuple(latest) > parse_version_tuple(current)


def check_github_release(
    *,
    current_version: str = APP_VERSION,
    proxy: Optional[str] = None,
    trust_env: bool = True,
    timeout: float = 8.0,
    api_url: str = GITHUB_RELEASES_API,
) -> UpdateInfo:
    """Query GitHub Releases API for the latest tag without raising on offline/network errors."""
    fallback_url = APP_GITHUB_URL.rstrip("/") + "/releases"
    try:
        handlers = []
        if proxy:
            handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        elif not trust_env:
            handlers.append(urllib.request.ProxyHandler({}))
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": f"{APP_NAME}/{current_version}",
                "Accept": "application/vnd.github+json",
            },
            method="GET",
        )
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return UpdateInfo(ok=False, current_version=current_version, release_url=fallback_url, error="Invalid response")
        tag = str(data.get("tag_name") or data.get("name") or "").strip()
        clean_latest = tag.lstrip("vV")
        html_url = str(data.get("html_url") or fallback_url).strip() or fallback_url
        body = str(data.get("body") or "").strip()[:1200]
        newer = is_newer_version(clean_latest, current_version)
        return UpdateInfo(
            ok=True,
            update_available=newer,
            current_version=current_version,
            latest_version=clean_latest,
            release_url=html_url,
            notes=body,
            assets={str(a.get("name")): str(a.get("browser_download_url")) for a in (data.get("assets") or [])
                    if isinstance(a, dict) and a.get("name") and a.get("browser_download_url")},
        )
    except urllib.error.HTTPError as e:
        log.debug("Update check HTTP error: %s", e.code)
        return UpdateInfo(ok=False, current_version=current_version, release_url=fallback_url, error=f"HTTP {e.code}")
    except Exception as e:
        log.debug("Update check skipped/offline: %s", e)
        return UpdateInfo(ok=False, current_version=current_version, release_url=fallback_url, error=str(e)[:200])


class UpdateCheckWorker(QtCore.QThread):
    """Non-blocking Qt background thread for startup or manual update checks."""

    sig_result = QtCore.Signal(object)  # UpdateInfo

    def __init__(
        self,
        *,
        current_version: str = APP_VERSION,
        proxy: Optional[str] = None,
        trust_env: bool = True,
        manual: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.current_version = current_version
        self.proxy = proxy
        self.trust_env = trust_env
        self.manual = manual

    def run(self):
        info = check_github_release(
            current_version=self.current_version,
            proxy=self.proxy,
            trust_env=self.trust_env,
        )
        self.sig_result.emit(info)
