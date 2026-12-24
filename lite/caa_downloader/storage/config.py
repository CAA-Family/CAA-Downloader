# -*- coding: utf-8 -*-
"""Lite Settings persistence (JSON + SQLite WAL)."""

import dataclasses
from dataclasses import asdict, dataclass, field
import json
import os
import secrets
import shutil
import time
from typing import List, Optional

from caa_downloader.constants import DEFAULT_USER_AGENT, HISTORY_CAP
from caa_downloader.paths import ensure_dir, platform_config_dir
from caa_downloader.storage.database import StateDatabase
from caa_downloader.storage.logger import get_logger
from caa_downloader.storage.secret_vault import is_protected_secret, protect_secret, unprotect_secret

log = get_logger("storage.config")
_SECRET_FIELDS = ("proxy_pass", "rpc_token")


def default_downloads_dir() -> str:
    return os.path.join(os.path.expanduser("~"), "Downloads")


@dataclass
class Settings:
    download_dir: str = field(default_factory=default_downloads_dir)
    concurrent_limit: int = 2
    theme: str = "frosted_daylight"       # frosted_daylight | modern_carbon
    language: str = "en"                  # en | fa | tr | az
    default_rate_limit_kbps: int = 0
    global_rate_limit_kbps: int = 0
    max_connections: int = 8
    per_host_limit: int = 8
    temp_dir: str = ""
    conflict_policy: str = "rename"       # rename | overwrite | skip
    clipboard_watch: bool = False
    notify: bool = True
    tray_hint_shown: bool = False
    proxy_mode: str = "system"            # system | custom | browser | none
    proxy_protocol: str = "http"
    proxy_host: str = ""
    proxy_port: str = ""
    proxy_user: str = ""
    proxy_pass: str = ""
    user_agent: str = DEFAULT_USER_AGENT
    rpc_enabled: bool = True
    rpc_port: int = 16890
    rpc_token: str = ""
    rpc_silent_start: bool = False
    browser_exception_domains: List[str] = field(default_factory=list)
    check_updates_on_startup: bool = True
    mark_of_the_web: bool = True          # tell Windows that finished files came from the Internet
    file_time_source: str = "download"    # download | server
    detect_html_pages: bool = True
    wait_for_network: bool = True
    stall_timeout_sec: int = 60           # 0 = off
    slow_speed_kbps: int = 0
    no_proxy_hosts: List[str] = field(default_factory=list)
    proxy_pac_url: str = ""
    recent_dirs: List[str] = field(default_factory=list)
    double_click_action: str = "default"  # default | file | folder | details
    reduce_motion: bool = False
    high_contrast: bool = False
    last_version: str = ""
    previous_version: str = ""
    logging_enabled: bool = True


@dataclass
class HistoryEntry:
    id: str
    url: str
    title: str
    filepath: str
    status: str
    timestamp: float
    error_message: str = ""
    is_playlist: bool = False


class ConfigManager:
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir or platform_config_dir()
        ensure_dir(self.base_dir)
        self.config_path = os.path.join(self.base_dir, "config.json")
        self.db_path = os.path.join(self.base_dir, "state.db")
        self.db = StateDatabase(self.db_path)
        self.first_run = not os.path.exists(self.config_path)
        self.settings = Settings()
        self.load()

    def load(self):
        needs_mig = False
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                known = {fl.name for fl in dataclasses.fields(Settings)}
                filtered = {k: v for k, v in data.items() if k in known}
                for sk in _SECRET_FIELDS:
                    rv = filtered.get(sk)
                    if isinstance(rv, str) and rv:
                        if not is_protected_secret(rv):
                            needs_mig = True
                        filtered[sk] = unprotect_secret(rv)
                self.settings = Settings(**filtered)
            except Exception as e:
                log.warning("Failed to load config.json: %s", e)
                # Keep the damaged file: the next save replaces config.json
                kept = f"{self.config_path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
                try:
                    shutil.copy2(self.config_path, kept)
                except OSError as copy_error:
                    log.warning("Could not keep the unreadable config.json: %s", copy_error)
        if self.settings.theme not in ("frosted_daylight", "modern_carbon"):
            self.settings.theme = "frosted_daylight"
        if not (self.settings.rpc_token or "").strip():
            self.settings.rpc_token = secrets.token_hex(16)
            self.save()
        elif needs_mig:
            self.save()

    def save(self):
        ensure_dir(self.base_dir)
        payload = asdict(self.settings)
        for sk in _SECRET_FIELDS:
            v = payload.get(sk)
            if isinstance(v, str) and v:
                payload[sk] = protect_secret(v)
        tmp = self.config_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.config_path)

    def add_history(self, entry: HistoryEntry):
        try:
            self.db.add_history(asdict(entry), cap=HISTORY_CAP)
        except Exception as e:
            log.warning("Failed to save history entry: %s", e)

    def read_history(self) -> List[HistoryEntry]:
        out: List[HistoryEntry] = []
        for row in self.db.read_history(limit=HISTORY_CAP):
            out.append(HistoryEntry(
                id=str(row.get("id", "")),
                url=str(row.get("url", "")),
                title=str(row.get("title", "")),
                filepath=str(row.get("filepath", "")),
                status=str(row.get("status", "")),
                timestamp=float(row.get("timestamp") or 0.0),
                error_message=str(row.get("error_message") or ""),
                is_playlist=bool(row.get("is_playlist")),
            ))
        return out

    def close(self):
        self.db.close()
