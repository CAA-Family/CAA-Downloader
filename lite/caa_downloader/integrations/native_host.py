# -*- coding: utf-8 -*-
"""
Zero-Config Browser Native Messaging Host + Auto-Launch + Multi-Browser HKCU Registry Integration.

How Zero-Config works (IDM-style):
1. `browser_extension/manifest.json` embeds a deterministic RSA-2048 public key (`"key"`) so Chromium
   browsers (Chrome, Edge, Brave, Opera, Vivaldi) ALWAYS assign the exact same Extension ID:
   `CHROME_EXTENSION_ID = "cphjhcedbflmkpenlgpdpcemgfoaknap"`.
2. Firefox uses `browser_specific_settings.gecko.id = "caa-downloader@caa.local"`.
3. When the user enables Native Messaging Host in Settings -> Proxy & Network (1 click, zero admin
   privileges — writes strictly to `HKCU`), CAA Downloader creates:
   - `%APPDATA%\\caa_downloader\\native_host\\caa_native_host.cmd`
   - `com.caa.downloader.chrome.json` & `com.caa.downloader.firefox.json`
   - `HKCU\\Software\\<Browser>\\NativeMessagingHosts\\com.caa.downloader` entries.
4. When the extension sends a `ping`, `get_config`, or `download` message over stdio Native Messaging:
   - This host reads `config.json` directly from `%APPDATA%\\caa_downloader\\config.json` (so the user
     NEVER manually copies a port or token!).
   - If CAA Downloader is currently closed when a download arrives, the host auto-launches CAA Downloader
     detached and waits up to 5s for `127.0.0.1:<rpc_port>/api/ping` before forwarding the download!
5. Security: NEVER logs `rpc_token` or `cookies`.
"""

import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from caa_downloader.constants import APP_NAME, APP_VERSION
from caa_downloader.paths import (
    app_dir,
    ensure_dir,
    find_resource_dir,
    is_frozen,
    main_executable,
    native_host_executable,
    platform_config_dir,
)

NATIVE_HOST_NAME = "com.caa.downloader"
CHROME_EXTENSION_ID = "cphjhcedbflmkpenlgpdpcemgfoaknap"
FIREFOX_EXTENSION_ID = "caa-downloader@caa.local"
# Ids that the Chrome Web Store and Edge Add-ons give to the published extension (add them after publishing)
STORE_EXTENSION_IDS: Tuple[str, ...] = ()
MAX_NATIVE_MSG_BYTES = 1024 * 1024  # 1 MiB safety limit

# HKCU registry locations for all major Windows browsers (no admin rights required)
BROWSER_REGISTRY_TARGETS: Dict[str, Dict[str, str]] = {
    "edge": {
        "name": "Microsoft Edge",
        "kind": "chromium",
        "reg_path": rf"Software\Microsoft\Edge\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": r"Software\Microsoft\Edge\Extensions",
    },
    "chrome": {
        "name": "Google Chrome",
        "kind": "chromium",
        "reg_path": rf"Software\Google\Chrome\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": r"Software\Google\Chrome\Extensions",
    },
    "brave": {
        "name": "Brave",
        "kind": "chromium",
        "reg_path": rf"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": r"Software\BraveSoftware\Brave-Browser\Extensions",
    },
    "opera": {
        "name": "Opera",
        "kind": "chromium",
        "reg_path": rf"Software\Opera Software\Opera Stable\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": r"Software\Opera Software\Opera Stable\Extensions",
    },
    "vivaldi": {
        "name": "Vivaldi",
        "kind": "chromium",
        "reg_path": rf"Software\Vivaldi\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": r"Software\Vivaldi\Extensions",
    },
    "firefox": {
        "name": "Mozilla Firefox",
        "kind": "firefox",
        "reg_path": rf"Software\Mozilla\NativeMessagingHosts\{NATIVE_HOST_NAME}",
        "ext_reg_path": "",
    },
}

_BROWSER_EXE_CANDIDATES: Dict[str, List[str]] = {
    "edge": [
        r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe",
        r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe",
    ],
    "chrome": [
        r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
    ],
    "brave": [
        r"%PROGRAMFILES%\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe",
    ],
    "opera": [
        r"%LOCALAPPDATA%\Programs\Opera\opera.exe",
        r"%LOCALAPPDATA%\Programs\Opera\launcher.exe",
        r"%PROGRAMFILES%\Opera\opera.exe",
    ],
    "vivaldi": [
        r"%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe",
        r"%PROGRAMFILES%\Vivaldi\Application\vivaldi.exe",
    ],
    "firefox": [
        r"%PROGRAMFILES%\Mozilla Firefox\firefox.exe",
        r"%PROGRAMFILES(X86)%\Mozilla Firefox\firefox.exe",
    ],
}

# Standard user-level Native Messaging Host directories on Linux and macOS (zero root required)
_LINUX_NMH_DIRS: Dict[str, Tuple[str, str]] = {
    "chrome": ("chromium", ".config/google-chrome/NativeMessagingHosts"),
    "chromium": ("chromium", ".config/chromium/NativeMessagingHosts"),
    "edge": ("chromium", ".config/microsoft-edge/NativeMessagingHosts"),
    "brave": ("chromium", ".config/BraveSoftware/Brave-Browser/NativeMessagingHosts"),
    "opera": ("chromium", ".config/opera/NativeMessagingHosts"),
    "vivaldi": ("chromium", ".config/vivaldi/NativeMessagingHosts"),
    "firefox": ("firefox", ".mozilla/native-messaging-hosts"),
}

_MACOS_NMH_DIRS: Dict[str, Tuple[str, str]] = {
    "chrome": ("chromium", "Library/Application Support/Google/Chrome/NativeMessagingHosts"),
    "chromium": ("chromium", "Library/Application Support/Chromium/NativeMessagingHosts"),
    "edge": ("chromium", "Library/Application Support/Microsoft Edge/NativeMessagingHosts"),
    "brave": ("chromium", "Library/Application Support/BraveSoftware/Brave-Browser/NativeMessagingHosts"),
    "opera": ("chromium", "Library/Application Support/com.operasoftware.Opera/NativeMessagingHosts"),
    "vivaldi": ("chromium", "Library/Application Support/Vivaldi/NativeMessagingHosts"),
    "firefox": ("firefox", "Library/Application Support/Mozilla/NativeMessagingHosts"),
}

_LINUX_BROWSER_BINS: Dict[str, List[str]] = {
    "edge": ["microsoft-edge", "microsoft-edge-stable"],
    "chrome": ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"],
    "brave": ["brave-browser", "brave"],
    "opera": ["opera"],
    "vivaldi": ["vivaldi", "vivaldi-stable"],
    "firefox": ["firefox", "firefox-esr"],
}

_MACOS_BROWSER_APPS: Dict[str, List[str]] = {
    "edge": ["/Applications/Microsoft Edge.app", "~/Applications/Microsoft Edge.app"],
    "chrome": ["/Applications/Google Chrome.app", "~/Applications/Google Chrome.app"],
    "brave": ["/Applications/Brave Browser.app", "~/Applications/Brave Browser.app"],
    "opera": ["/Applications/Opera.app", "~/Applications/Opera.app"],
    "vivaldi": ["/Applications/Vivaldi.app", "~/Applications/Vivaldi.app"],
    "firefox": ["/Applications/Firefox.app", "~/Applications/Firefox.app"],
}


def compute_chromium_extension_id(public_key_b64: str) -> str:
    """Compute Chromium's 32-char 'a'..'p' Extension ID from Base64 DER SubjectPublicKeyInfo."""
    der = base64.b64decode((public_key_b64 or "").strip())
    digest = hashlib.sha256(der).digest()[:16]
    return "".join(
        chr(ord("a") + ((b >> 4) & 0xF)) + chr(ord("a") + (b & 0xF))
        for b in digest
    )


def detect_installed_browsers() -> List[Dict[str, Any]]:
    """Detect installed browsers on Windows, Linux, and macOS without mutating system state."""
    results: List[Dict[str, Any]] = []
    for bid, meta in BROWSER_REGISTRY_TARGETS.items():
        exe_found = ""
        if sys.platform == "win32":
            for tmpl in _BROWSER_EXE_CANDIDATES.get(bid, []):
                expanded = os.path.expandvars(tmpl)
                if expanded and os.path.isfile(expanded):
                    exe_found = expanded
                    break
        elif sys.platform == "darwin":
            for cand in _MACOS_BROWSER_APPS.get(bid, []):
                expanded = os.path.expanduser(cand)
                if expanded and os.path.isdir(expanded):
                    exe_found = expanded
                    break
        else:
            for bin_name in _LINUX_BROWSER_BINS.get(bid, []):
                hit = shutil.which(bin_name)
                if hit:
                    exe_found = hit
                    break
        results.append({
            "id": bid,
            "name": meta["name"],
            "kind": meta["kind"],
            "installed": bool(exe_found),
            "exe_path": exe_found,
        })
    return results


def browser_extension_dir() -> str:
    """Return absolute path to the bundled `browser_extension/` directory."""
    found = find_resource_dir("browser_extension")
    return found if found else os.path.join(app_dir(), "browser_extension")


def native_host_dir(base_dir: Optional[str] = None) -> str:
    root = base_dir if base_dir else platform_config_dir()
    return os.path.join(root, "native_host")


def build_native_host_launcher_cmd() -> str:
    """Build the Windows `.cmd` launcher content for the Native Messaging Host."""
    if is_frozen():
        helper = native_host_executable()
        if helper:
            return f'@echo off\r\n"{helper}" %*\r\n'
        return f'@echo off\r\n"{main_executable()}" --native-host %*\r\n'
    py_exe = sys.executable
    # Ensure stdout/stdin remain connected (use python.exe rather than pythonw.exe for stdio pipe)
    if py_exe.lower().endswith("pythonw.exe"):
        cand = py_exe[:-11] + "python.exe"
        if os.path.isfile(cand):
            py_exe = cand
    project_root = app_dir()
    return (
        "@echo off\r\n"
        f'set "PYTHONPATH={project_root};%PYTHONPATH%"\r\n'
        f'"{py_exe}" -u -m caa_downloader.integrations.native_host %*\r\n'
    )


def build_native_host_launcher_sh() -> str:
    """Build the Linux/macOS POSIX shell launcher content for the Native Messaging Host."""
    if is_frozen():
        helper = native_host_executable()
        if helper:
            return f"#!/usr/bin/env bash\nexec {shlex.quote(helper)} \"$@\"\n"
        return f"#!/usr/bin/env bash\nexec {shlex.quote(main_executable())} --native-host \"$@\"\n"
    py_exe = shlex.quote(sys.executable)
    project_root = shlex.quote(app_dir())
    return (
        "#!/usr/bin/env bash\n"
        f"export PYTHONPATH={project_root}:\"${{PYTHONPATH:-}}\"\n"
        f"exec {py_exe} -u -m caa_downloader.integrations.native_host \"$@\"\n"
    )


def _posix_nmh_map() -> Dict[str, Tuple[str, str]]:
    return _MACOS_NMH_DIRS if sys.platform == "darwin" else _LINUX_NMH_DIRS


def _posix_manifest_path(browser: str, posix_home: Optional[str] = None) -> Optional[Tuple[str, str]]:
    entry = _posix_nmh_map().get(browser)
    if not entry:
        return None
    kind, rel_dir = entry
    home = os.path.abspath(posix_home) if posix_home else os.path.expanduser("~")
    if sys.platform != "darwin" and rel_dir.startswith(".config/"):
        xdg = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
        if xdg and not posix_home:
            rel_sub = rel_dir[len(".config/"):]
            return kind, os.path.join(xdg, rel_sub, f"{NATIVE_HOST_NAME}.json")
    return kind, os.path.join(home, rel_dir, f"{NATIVE_HOST_NAME}.json")


def build_manifest_dict(kind: str, launcher_path: str, *, extension_id: str = CHROME_EXTENSION_ID) -> Dict[str, Any]:
    """Build Chromium or Firefox Native Messaging Host manifest JSON payload."""
    base = {
        "name": NATIVE_HOST_NAME,
        "description": f"{APP_NAME} Zero-Config Native Messaging Host",
        "path": os.path.abspath(launcher_path),
        "type": "stdio",
    }
    if kind == "firefox":
        base["allowed_extensions"] = [FIREFOX_EXTENSION_ID]
    else:
        base["allowed_origins"] = [f"chrome-extension://{i}/" for i in (extension_id, *STORE_EXTENSION_IDS)]
    return base


def _full_reg_path(reg_path: str, hkcu_prefix: str = "") -> str:
    pref = (hkcu_prefix or "").strip("\\")
    return f"{pref}\\{reg_path}" if pref else reg_path


def register_native_host(
    *,
    base_dir: Optional[str] = None,
    hkcu_prefix: str = "",
    browsers: Optional[List[str]] = None,
    posix_home: Optional[str] = None,
) -> Tuple[bool, str, Dict[str, str]]:
    """
    Create launcher (`.cmd` on Windows / `.sh` on Linux & macOS, or direct frozen helper binary)
    plus Chrome/Firefox Native Messaging manifests and register them per-user (HKCU on Windows,
    standard `NativeMessagingHosts` directories on Linux/macOS).
    Pass `hkcu_prefix` (Windows) or `posix_home` (Linux/macOS) in automated tests for isolation.
    Returns `(ok, error_message, {browser_id: manifest_path})`.
    """
    nh_dir = native_host_dir(base_dir)
    try:
        ensure_dir(nh_dir)
        # In frozen builds with our console helper `caa_native_host`, point browser manifests
        # directly to the native binary (zero wrapper script, guaranteed binary stdin/stdout).
        direct_exe = native_host_executable() if is_frozen() else None
        if direct_exe:
            host_exec_path = direct_exe
        elif sys.platform == "win32":
            host_exec_path = os.path.join(nh_dir, "caa_native_host.cmd")
            with open(host_exec_path, "w", encoding="utf-8", newline="") as f:
                f.write(build_native_host_launcher_cmd())
        else:
            host_exec_path = os.path.join(nh_dir, "caa_native_host.sh")
            with open(host_exec_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(build_native_host_launcher_sh())
            try:
                os.chmod(host_exec_path, 0o755)
            except OSError:
                pass

        chrome_manifest = os.path.join(nh_dir, f"{NATIVE_HOST_NAME}.chrome.json")
        firefox_manifest = os.path.join(nh_dir, f"{NATIVE_HOST_NAME}.firefox.json")
        chrome_payload = build_manifest_dict("chromium", host_exec_path)
        firefox_payload = build_manifest_dict("firefox", host_exec_path)
        with open(chrome_manifest, "w", encoding="utf-8") as f:
            json.dump(chrome_payload, f, indent=2)
        with open(firefox_manifest, "w", encoding="utf-8") as f:
            json.dump(firefox_payload, f, indent=2)
    except Exception as e:
        return False, f"Failed writing native host files: {e}", {}

    written: Dict[str, str] = {}

    if sys.platform != "win32":
        posix_map = _posix_nmh_map()
        targets = browsers if browsers is not None else list(posix_map.keys())
        try:
            for bid in targets:
                res = _posix_manifest_path(bid, posix_home=posix_home)
                if not res:
                    continue
                kind, dst_json = res
                os.makedirs(os.path.dirname(dst_json), exist_ok=True)
                payload = firefox_payload if kind == "firefox" else chrome_payload
                with open(dst_json, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2)
                written[bid] = dst_json
            return True, "", written
        except Exception as e:
            return False, f"Failed writing POSIX Native Messaging manifests: {e}", written

    targets = browsers if browsers is not None else list(BROWSER_REGISTRY_TARGETS.keys())
    try:
        import winreg
        for bid in targets:
            meta = BROWSER_REGISTRY_TARGETS.get(bid)
            if not meta:
                continue
            mpath = firefox_manifest if meta["kind"] == "firefox" else chrome_manifest
            rpath = _full_reg_path(meta["reg_path"], hkcu_prefix)
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rpath, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, mpath)
            written[bid] = mpath
        return True, "", written
    except Exception as e:
        return False, f"Failed writing HKCU Native Messaging keys: {e}", written


def unregister_native_host(
    *,
    hkcu_prefix: str = "",
    browsers: Optional[List[str]] = None,
    posix_home: Optional[str] = None,
) -> Tuple[bool, str]:
    """Remove Native Messaging Host entries cleanly across Windows, Linux, and macOS."""
    if sys.platform != "win32":
        posix_map = _posix_nmh_map()
        targets = browsers if browsers is not None else list(posix_map.keys())
        try:
            for bid in targets:
                res = _posix_manifest_path(bid, posix_home=posix_home)
                if not res:
                    continue
                _kind, dst_json = res
                if os.path.isfile(dst_json):
                    try:
                        os.remove(dst_json)
                    except OSError:
                        pass
            return True, ""
        except Exception as e:
            return False, str(e)

    targets = browsers if browsers is not None else list(BROWSER_REGISTRY_TARGETS.keys())
    try:
        import winreg
        for bid in targets:
            meta = BROWSER_REGISTRY_TARGETS.get(bid)
            if not meta:
                continue
            rpath = _full_reg_path(meta["reg_path"], hkcu_prefix)
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rpath)
            except FileNotFoundError:
                pass
            except OSError:
                pass
        return True, ""
    except Exception as e:
        return False, str(e)


def is_native_host_registered(
    *,
    hkcu_prefix: str = "",
    browser: str = "edge",
    posix_home: Optional[str] = None,
) -> bool:
    """Return True if Native Messaging Host entry exists and points to a valid manifest/launcher."""
    if sys.platform != "win32":
        res = _posix_manifest_path(browser, posix_home=posix_home)
        if not res:
            return False
        _kind, dst_json = res
        if not os.path.isfile(dst_json):
            return False
        try:
            with open(dst_json, "r", encoding="utf-8") as f:
                data = json.load(f)
            lpath = str(data.get("path") or "")
            return bool(lpath) and os.path.isfile(lpath)
        except Exception:
            return False

    meta = BROWSER_REGISTRY_TARGETS.get(browser)
    if not meta:
        return False
    rpath = _full_reg_path(meta["reg_path"], hkcu_prefix)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rpath, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "")
            return bool(val) and os.path.isfile(str(val))
    except OSError:
        return False


def native_host_status(*, hkcu_prefix: str = "", posix_home: Optional[str] = None) -> Dict[str, bool]:
    """Return `{browser_id: is_registered}` map for all supported browsers."""
    return {
        bid: is_native_host_registered(hkcu_prefix=hkcu_prefix, browser=bid, posix_home=posix_home)
        for bid in BROWSER_REGISTRY_TARGETS
    }


def register_external_extension_store_id(
    browser: str,
    store_extension_id: str,
    update_url: str,
    *,
    hkcu_prefix: str = "",
) -> Tuple[bool, str]:
    """
    Scaffold for future Chrome Web Store / Edge Add-ons auto-install via HKCU External Extensions:
    writes `HKCU\\Software\\...\\Extensions\\<store_extension_id>` with `update_url`.
    """
    meta = BROWSER_REGISTRY_TARGETS.get(browser)
    if not meta or not meta.get("ext_reg_path"):
        return False, f"Browser '{browser}' does not support Chromium External Extensions registry."
    if not store_extension_id or not update_url:
        return False, "Missing extension id or update_url."
    if sys.platform != "win32":
        return False, "Windows only"
    try:
        import winreg
        rpath = _full_reg_path(f"{meta['ext_reg_path']}\\{store_extension_id}", hkcu_prefix)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rpath, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "update_url", 0, winreg.REG_SZ, update_url)
        return True, ""
    except Exception as e:
        return False, str(e)


# ==================== Native Messaging Stdio Wire Protocol ====================

def _read_exact(stream, n: int) -> bytes:
    """Read exactly `n` bytes from binary stream, handling partial pipe reads cleanly."""
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return b""
        buf.extend(chunk)
    return bytes(buf)


def read_native_message(stream) -> Optional[Dict[str, Any]]:
    """Read one 4-byte little-endian length-prefixed JSON message from binary `stream`."""
    raw_len = _read_exact(stream, 4)
    if not raw_len or len(raw_len) < 4:
        return None
    msg_len = struct.unpack("<I", raw_len)[0]
    if msg_len == 0 or msg_len > MAX_NATIVE_MSG_BYTES:
        return None
    raw_body = _read_exact(stream, msg_len)
    if not raw_body or len(raw_body) < msg_len:
        return None
    try:
        obj = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def write_native_message(stream, payload: Dict[str, Any]) -> None:
    """Write one 4-byte little-endian length-prefixed JSON message to binary `stream`."""
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("<I", len(encoded)))
    stream.write(encoded)
    stream.flush()


# ==================== Zero-Config Bridge & Auto-Launch ====================

def _load_caa_config_dict() -> Dict[str, Any]:
    """Read `%APPDATA%\\caa_downloader\\config.json` directly (no Qt/GUI needed), decrypting `rpc_token`."""
    conf_path = os.path.join(platform_config_dir(), "config.json")
    try:
        with open(conf_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return {}
            raw_tok = data.get("rpc_token")
            if isinstance(raw_tok, str) and raw_tok:
                try:
                    from caa_downloader.storage.secret_vault import unprotect_secret
                    data["rpc_token"] = unprotect_secret(raw_tok)
                except Exception:
                    pass
            return data
    except Exception:
        return {}


_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_json_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 2.5,
) -> Tuple[int, Dict[str, Any]]:
    req_headers = dict(headers or {})
    raw_data = None
    if body is not None:
        raw_data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw_data, headers=req_headers, method=method)
    try:
        # Always bypass system proxies/VPNs for 127.0.0.1 loopback calls
        with _LOOPBACK_OPENER.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            txt = resp.read().decode("utf-8", errors="replace")
            return status, json.loads(txt) if txt else {}
    except urllib.error.HTTPError as e:
        try:
            txt = e.read().decode("utf-8", errors="replace")
            return e.code, json.loads(txt) if txt else {"ok": False}
        except Exception:
            return e.code, {"ok": False}
    except Exception:
        return 0, {}


def launch_caa_app_detached(background: bool = True) -> bool:
    """Spawn CAA Downloader completely detached so it survives Native Host process exit.
    When `background=True` (default for browser auto-launch), passes `--background` so
    MainWindow stays hidden in Tray and only the mini-dialog for the incoming download opens.
    """
    try:
        if is_frozen():
            cmd = [main_executable()]
        else:
            py_exe = sys.executable
            if py_exe.lower().endswith("python.exe"):
                pyw = py_exe[:-10] + "pythonw.exe"
                if os.path.isfile(pyw):
                    py_exe = pyw
            launcher = os.path.join(app_dir(), "CAA Downloader Lite.py")
            cmd = [py_exe, launcher]
        if background:
            cmd.append("--background")
        flags = 0
        popen_kwargs: Dict[str, Any] = {
            "cwd": os.path.dirname(cmd[0]) if is_frozen() else app_dir(),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
        }
        if sys.platform == "win32":
            flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
            )
            popen_kwargs["creationflags"] = flags
        else:
            popen_kwargs["start_new_session"] = True
        subprocess.Popen(cmd, **popen_kwargs)
        return True
    except Exception:
        return False


def handle_native_request(
    msg: Dict[str, Any],
    *,
    config_loader: Optional[Callable[[], Dict[str, Any]]] = None,
    http_client: Optional[Callable[..., Tuple[int, Dict[str, Any]]]] = None,
    app_launcher: Optional[Callable[[], bool]] = None,
    launch_wait_seconds: float = 5.5,
) -> Dict[str, Any]:
    """
    Process a single Native Messaging request (`ping` | `get_config` | `download`).
    Dependency-injected (`config_loader`, `http_client`, `app_launcher`) for clean isolated testing.
    """
    cfg = (config_loader or _load_caa_config_dict)()
    http_fn = http_client or _http_json_request
    launcher_fn = app_launcher or launch_caa_app_detached

    port = int(cfg.get("rpc_port") or 16890)
    token = str(cfg.get("rpc_token") or "").strip()
    exceptions = [str(x).strip() for x in (cfg.get("browser_exception_domains") or []) if str(x).strip()]
    rpc_enabled = bool(cfg.get("rpc_enabled", True))
    headers = {"X-CAA-Token": token} if token else {}
    ext_version = re.sub(r"[^0-9.]", "", str(msg.get("ext_version") or ""))[:20]
    ping_headers = dict(headers, **({"X-CAA-Client": f"ext/{ext_version}"} if ext_version else {}))

    action = str(msg.get("action") or msg.get("type") or "").strip().lower()

    if action == "get_config":
        return {
            "ok": True,
            "mode": "native",
            "rpc_enabled": rpc_enabled,
            "exceptions": exceptions,
            "version": APP_VERSION,
        }

    if action == "ping":
        if not rpc_enabled:
            return {
                "ok": True,
                "mode": "native",
                "reachable": False,
                "auth": False,
                "app_running": False,
                "auto_launch": False,
                "rpc_enabled": False,
                "version": APP_VERSION,
                "exceptions": exceptions,
            }
        status, data = http_fn("GET", f"http://127.0.0.1:{port}/api/ping", headers=ping_headers, timeout=1.5)
        running = (status == 200 and bool(data.get("ok")))
        return {
            "ok": True,
            "mode": "native",
            "reachable": True,
            "auth": True if (not running or data.get("auth")) else False,
            "app_running": running,
            "auto_launch": True,
            "version": data.get("version") or APP_VERSION,
            "exceptions": exceptions,
        }

    if action == "download":
        if not rpc_enabled:
            return {"ok": False, "error": "Browser integration is disabled in settings"}
        url = str(msg.get("url") or "").strip()
        if not url:
            return {"ok": False, "error": "Missing URL"}
        # 1) Check if CAA Downloader listener is alive
        status, data = http_fn("GET", f"http://127.0.0.1:{port}/api/ping", headers=headers, timeout=1.2)
        if not (status == 200 and data.get("ok")):
            # Auto-launch CAA Downloader detached in background tray mode and wait for readiness!
            launched = launcher_fn()
            if not launched:
                return {"ok": False, "error": "Failed to launch CAA Downloader"}
            deadline = time.monotonic() + max(0.5, float(launch_wait_seconds))
            ready = False
            while time.monotonic() < deadline:
                time.sleep(0.25)
                # Reload config in case first-run generated a fresh rpc_token
                cfg = (config_loader or _load_caa_config_dict)()
                port = int(cfg.get("rpc_port") or port)
                token = str(cfg.get("rpc_token") or token).strip()
                headers = {"X-CAA-Token": token} if token else {}
                st2, d2 = http_fn("GET", f"http://127.0.0.1:{port}/api/ping", headers=headers, timeout=1.0)
                if st2 == 200 and d2.get("ok"):
                    ready = True
                    break
            if not ready:
                return {"ok": False, "error": "CAA Downloader launched but did not become ready in time"}

        payload = {
            "url": url,
            "filename": str(msg.get("filename") or "").strip()[:240],
            "referer": str(msg.get("referer") or "").strip()[:2048],
            "cookies": str(msg.get("cookies") or "").strip()[:16384],
            "user_agent": str(msg.get("user_agent") or "").strip()[:512],
            "silent": bool(msg.get("silent", False)),
        }
        st3, d3 = http_fn(
            "POST",
            f"http://127.0.0.1:{port}/api/download",
            headers=headers,
            body=payload,
            timeout=3.0,
        )
        if st3 == 200 and d3.get("ok"):
            return {"ok": True, "accepted": True, "mode": "native"}
        return {"ok": False, "status": st3, "error": str(d3.get("error") or "CAA Downloader rejected the request")}


    if action == "batch_download":
        if not rpc_enabled:
            return {"ok": False, "error": "Browser integration is disabled in settings"}
        items = msg.get("items")
        if not isinstance(items, list) or not items:
            return {"ok": False, "error": "Missing batch items"}
        status, data = http_fn("GET", f"http://127.0.0.1:{port}/api/ping", headers=headers, timeout=1.2)
        if not (status == 200 and data.get("ok")):
            launched = launcher_fn()
            if not launched:
                return {"ok": False, "error": "Failed to launch CAA Downloader"}
            deadline = time.monotonic() + max(0.5, float(launch_wait_seconds))
            ready = False
            while time.monotonic() < deadline:
                time.sleep(0.25)
                cfg = (config_loader or _load_caa_config_dict)()
                port = int(cfg.get("rpc_port") or port)
                token = str(cfg.get("rpc_token") or token).strip()
                headers = {"X-CAA-Token": token} if token else {}
                st2, d2 = http_fn("GET", f"http://127.0.0.1:{port}/api/ping", headers=headers, timeout=1.0)
                if st2 == 200 and d2.get("ok"):
                    ready = True
                    break
            if not ready:
                return {"ok": False, "error": "CAA Downloader launched but did not become ready in time"}
        raw_sets = msg.get("cookie_sets")
        payload = {
            "items": items[:500],
            "cookie_sets": [str(c or "")[:16384] for c in raw_sets[:500]] if isinstance(raw_sets, list) else [],
            "referer": str(msg.get("referer") or "").strip()[:2048],
            "cookies": str(msg.get("cookies") or "").strip()[:16384],
            "user_agent": str(msg.get("user_agent") or "").strip()[:512],
        }
        st3, d3 = http_fn("POST", f"http://127.0.0.1:{port}/api/batch", headers=headers, body=payload, timeout=3.0)
        if st3 == 200 and d3.get("ok"):
            return {"ok": True, "accepted": True, "count": int(d3.get("count") or len(items)), "mode": "native"}
        return {"ok": False, "status": st3, "error": str(d3.get("error") or "CAA Downloader rejected the batch")}

    if action == "get_tasks":
        if not rpc_enabled:
            return {"ok": True, "app_running": False, "tasks": [], "total_speed": 0}
        st, d = http_fn("GET", f"http://127.0.0.1:{port}/api/tasks", headers=headers, timeout=1.5)
        if st == 200 and d.get("ok"):
            return {
                "ok": True,
                "app_running": True,
                "total_speed": float(d.get("total_speed") or 0.0),
                "active_count": int(d.get("active_count") or 0),
                "tasks": list(d.get("tasks") or []),
            }
        return {"ok": True, "app_running": False, "tasks": [], "total_speed": 0}

    if action == "task_action":
        if not rpc_enabled:
            return {"ok": False, "error": "Browser integration is disabled"}
        tid = str(msg.get("task_id") or "").strip()
        op = str(msg.get("op") or "").strip().lower()
        if not tid or op not in ("pause", "resume"):
            return {"ok": False, "error": "Invalid task action"}
        st, d = http_fn("POST", f"http://127.0.0.1:{port}/api/tasks/{tid}/{op}", headers=headers, body={}, timeout=2.0)
        if st == 200 and d.get("ok"):
            return {"ok": True, "task_id": tid, "action": op}
        return {"ok": False, "status": st, "error": str(d.get("error") or "Action failed")}


    return {"ok": False, "error": f"Unknown action: {action}"}


def run_native_host_stdio() -> int:
    """Entry point invoked by browser Native Messaging runtime over stdin/stdout binary pipes."""
    if sys.stdin is None or sys.stdout is None:
        return 1
    if sys.platform == "win32":
        import msvcrt
        try:
            msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
        except Exception:
            return 1
    stdin_buf = getattr(sys.stdin, "buffer", None)
    stdout_buf = getattr(sys.stdout, "buffer", None)
    if stdin_buf is None or stdout_buf is None:
        return 1
    while True:
        msg = read_native_message(stdin_buf)
        if msg is None:
            break
        try:
            resp = handle_native_request(msg)
        except Exception as e:
            resp = {"ok": False, "error": str(e)}
        write_native_message(stdout_buf, resp)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_native_host_stdio())
