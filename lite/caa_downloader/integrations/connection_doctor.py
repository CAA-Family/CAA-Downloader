# -*- coding: utf-8 -*-
"""Finds out why the browser extension cannot reach the application, step by step."""

import json
import os
import sys
import time
from typing import Any, Dict, List, Optional

from caa_downloader.integrations.native_host import (
    CHROME_EXTENSION_ID,
    FIREFOX_EXTENSION_ID,
    NATIVE_HOST_NAME,
    _http_json_request,
    detect_installed_browsers,
    is_native_host_registered,
    native_host_dir,
    register_native_host,
)


def tr(text: str) -> str:
    """Marks a string for translation; the dialog translates it when it shows it."""
    return text


OK, WARN, FAIL = "ok", "warn", "fail"


def _check(key: str, state: str, title: str, advice: str = "", detail: str = "") -> Dict[str, str]:
    return {"key": key, "state": state, "title": title, "advice": advice, "detail": detail}


def _broken_manifests(base_dir: Optional[str]) -> List[str]:
    """Problems of the files the browsers read to start the bridge."""
    problems = []
    for kind, field, ext_id in (("chrome", "allowed_origins", CHROME_EXTENSION_ID),
                                ("firefox", "allowed_extensions", FIREFOX_EXTENSION_ID)):
        path = os.path.join(native_host_dir(base_dir), f"{NATIVE_HOST_NAME}.{kind}.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            problems.append(os.path.basename(path))
            continue
        if not os.path.isfile(str(data.get("path") or "")):
            problems.append(str(data.get("path") or "?"))
        elif not any(ext_id in str(x) for x in data.get(field) or []):
            problems.append(os.path.basename(path))
    return problems


def run_checks(settings, rpc_server=None, *, base_dir: Optional[str] = None, hkcu_prefix: str = "",
               browsers: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, str]]:
    """Every step between the extension and the application; may block for a few seconds."""
    out = []
    if not settings.rpc_enabled:
        out.append(_check("enabled", FAIL, tr("Browser integration is turned off"), tr("Use Repair to turn it on.")))
    else:
        out.append(_check("enabled", OK, tr("Browser integration is turned on")))

    port = int(settings.rpc_port or 0)
    status, data = _http_json_request("GET", f"http://127.0.0.1:{port}/api/ping",
                                      headers={"X-CAA-Token": settings.rpc_token}, timeout=2.0)
    if status == 200 and data.get("app") and data.get("auth"):
        out.append(_check("port", OK, tr("The application answers on its local port"), detail=str(port)))
    elif status == 200 and data.get("app"):
        out.append(_check("port", FAIL, tr("The access key does not match"),
                          tr("Use Repair, then copy the new key into the extension if you connect manually."), str(port)))
    elif status:
        out.append(_check("port", FAIL, tr("Another program uses the local port"),
                          tr("Choose another Connection Port in Settings."), str(port)))
    else:
        out.append(_check("port", FAIL, tr("The application does not answer on its local port"),
                          tr("Use Repair. If it stays like this, a firewall or another program blocks the port."), str(port)))

    installed = [b for b in (detect_installed_browsers() if browsers is None else browsers) if b.get("installed")]
    missing = [b for b in installed if not is_native_host_registered(hkcu_prefix=hkcu_prefix, browser=b["id"])]
    if not installed:
        out.append(_check("browsers", WARN, tr("No supported browser was found")))
    elif missing:
        out.append(_check("browsers", FAIL, tr("The automatic connection is not registered for some browsers"),
                          tr("Use Repair to register it."), ", ".join(b["name"] for b in missing)))
    else:
        out.append(_check("browsers", OK, tr("The automatic connection is registered"),
                          detail=", ".join(b["name"] for b in installed)))
        broken = _broken_manifests(base_dir)
        if broken:
            out.append(_check("bridge", FAIL, tr("The bridge files are missing or belong to an old location"),
                              tr("Use Repair to write them again."), ", ".join(broken)))
        else:
            out.append(_check("bridge", OK, tr("The bridge files are in place")))

    last = getattr(rpc_server, "last_extension_contact", None)
    if last:
        minutes = int((time.time() - last["time"]) // 60)
        out.append(_check("extension", OK, tr("The extension has contacted the application"),
                          detail=f"v{last['version']} · {minutes} min"))
    else:
        out.append(_check("extension", WARN, tr("No extension has contacted the application since it started"),
                          tr("Open the extension's popup in the browser once. If nothing changes, install or reload the extension.")))
    return out


def repair(settings, rpc_server=None, *, base_dir: Optional[str] = None, hkcu_prefix: str = "") -> List[str]:
    """Do everything that can be repaired from here; returns the errors that are left."""
    errors = []
    settings.rpc_enabled = True
    if rpc_server is not None and not rpc_server.start(settings.rpc_port, settings.rpc_token):
        errors.append(f"Port {settings.rpc_port} could not be opened")
    ok, err, _written = register_native_host(base_dir=base_dir, hkcu_prefix=hkcu_prefix)
    if not ok:
        errors.append(err)
    return errors


def report_text(checks: List[Dict[str, str]], app_version: str) -> str:
    """Plain text for a support request; holds no access key and no user folder."""
    home = os.path.expanduser("~")
    lines = [f"CAA Downloader {app_version} | {sys.platform}"]
    lines += [f"[{c['state'].upper()}] {c['title']}" + (f" ({c['detail'].replace(home, '~')})" if c["detail"] else "")
              for c in checks]
    return "\n".join(lines)
