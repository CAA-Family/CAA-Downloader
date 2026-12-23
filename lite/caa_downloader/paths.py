# -*- coding: utf-8 -*-
"""PyInstaller-safe path and bundled resource resolution."""

import os
import sys
from typing import Optional


def is_frozen() -> bool:
    """True when running inside a PyInstaller / frozen executable."""
    return bool(getattr(sys, "frozen", False))


def exe_dir() -> str:
    """Directory next to the running .exe (frozen) or project root (source)."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    # caa_downloader/paths.py -> project root is parent of caa_downloader/
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bundle_dir() -> str:
    """PyInstaller extraction directory (_MEIPASS) when frozen --onefile, else exe_dir."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return os.path.abspath(meipass)
    return exe_dir()


def app_dir() -> str:
    """Backward-compatible alias for the application root directory."""
    return exe_dir()


def appimage_path() -> Optional[str]:
    """The .AppImage file this process was started from; the folder it runs in disappears when it ends."""
    path, mounted = os.environ.get("APPIMAGE", ""), os.environ.get("APPDIR", "")
    if not is_frozen() or not path or not mounted or not os.path.isfile(path):
        return None
    # both variables are inherited by programs that some other AppImage starts
    inside = os.path.abspath(sys.executable).startswith(os.path.join(os.path.abspath(mounted), ""))
    return os.path.abspath(path) if inside else None


def main_executable() -> str:
    """
    Resolve the primary GUI executable path when frozen (`CAA Downloader.exe` on Windows,
    `CAA Downloader` on Linux/macOS), even when invoked from the companion `caa_native_host` helper.
    """
    if is_frozen():
        image = appimage_path()
        if image:
            return image
        cur = os.path.abspath(sys.executable)
        main_name = "CAA Downloader Lite.exe" if sys.platform.startswith("win") else "CAA Downloader Lite"
        if os.path.basename(cur).lower() != main_name.lower():
            sibling = os.path.join(os.path.dirname(cur), main_name)
            if os.path.isfile(sibling):
                return sibling
        return cur
    return os.path.abspath(sys.executable)


def native_host_executable() -> Optional[str]:
    """Locate the compiled console-subsystem `caa_native_host` helper next to the frozen app.
    Never resolves inside ephemeral `_MEIPASS` temp directories because browser manifests persist paths.
    """
    if not is_frozen() or appimage_path():
        return None
    nh_name = "caa_native_host.exe" if sys.platform.startswith("win") else "caa_native_host"
    cand = os.path.join(exe_dir(), nh_name)
    if os.path.isfile(cand):
        return os.path.abspath(cand)
    return None


def find_resource_dir(dirname: str) -> Optional[str]:
    """Locate a bundled resource directory (e.g. `browser_extension`) across exe_dir and _MEIPASS."""
    if not dirname:
        return None
    if os.path.isabs(dirname) and os.path.isdir(dirname):
        return dirname
    seen = set()
    for d in (exe_dir(), bundle_dir()):
        if not d:
            continue
        norm = os.path.normcase(os.path.abspath(d))
        if norm in seen:
            continue
        seen.add(norm)
        cand = os.path.join(d, dirname)
        if os.path.isdir(cand):
            return cand
    return None


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def platform_config_dir(app_name: str = "caa_downloader_lite") -> str:
    """
    Resolve writable user data directory across Windows, Linux, and macOS.
    Supports Portable Mode when a 'portable.flag' file exists next to the executable/script.
    - Windows: `%APPDATA%\\caa_downloader`
    - Linux:   `$XDG_CONFIG_HOME/caa_downloader` (fallback `~/.config/caa_downloader`)
    - macOS:   `~/Library/Application Support/CAA Downloader`
    """
    portable_flag = os.path.join(exe_dir(), "portable.flag")
    if os.path.isfile(portable_flag):
        return os.path.join(exe_dir(), "data")
    home = os.path.expanduser("~")
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
        return os.path.join(base, app_name)
    if sys.platform == "darwin":
        mac_name = "CAA Downloader Lite" if app_name == "caa_downloader_lite" else app_name
        return os.path.join(home, "Library", "Application Support", mac_name)
    xdg_config = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
    base = xdg_config if xdg_config else os.path.join(home, ".config")
    return os.path.join(base, app_name)


def find_resource(filename: str) -> Optional[str]:
    """Locate a bundled or user-supplied asset across exe dir, PyInstaller _MEIPASS, and config dir."""
    if not filename:
        return None
    if os.path.isabs(filename) and os.path.exists(filename):
        return filename
    search_dirs = [exe_dir(), bundle_dir(), platform_config_dir()]
    seen = set()
    for d in search_dirs:
        if not d:
            continue
        norm = os.path.normcase(os.path.abspath(d))
        if norm in seen:
            continue
        seen.add(norm)
        cand = os.path.join(d, filename)
        if os.path.isfile(cand):
            return cand
    return None


def _find_bundled_binary(base_name: str) -> Optional[str]:
    names = [f"{base_name}.exe", base_name] if sys.platform.startswith("win") else [base_name]
    search_dirs = [exe_dir(), bundle_dir()]
    seen = set()
    for d in search_dirs:
        norm = os.path.normcase(os.path.abspath(d))
        if norm in seen:
            continue
        seen.add(norm)
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None
