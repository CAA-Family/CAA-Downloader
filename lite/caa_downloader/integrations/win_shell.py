# -*- coding: utf-8 -*-
"""
Native Windows 10/11 Shell integration (`ITaskbarList3` Taskbar Progress + Interactive Toast Notifications).

Design guarantees:
- Pure Python stdlib (`ctypes`, `pathlib`, `subprocess`, `xml.sax.saxutils`) — zero heavy external packages.
- Safe no-op on non-Windows platforms or headless/offscreen Qt test runs (`QT_QPA_PLATFORM=offscreen`).
- Interactive Toast notifications include "Open File" and "Show in Folder" actions when a local file exists,
  and fall back gracefully to `QSystemTrayIcon.showMessage` whenever native Toast is unavailable.
"""

import base64
import ctypes
import os
import pathlib
import subprocess
import sys
import threading
from typing import Iterable, Optional, Tuple
from xml.sax.saxutils import escape as _xml_escape

from caa_downloader.constants import APP_NAME
from caa_downloader.core.models import TaskStatus
from caa_downloader.storage.logger import get_logger

log = get_logger("integrations.win_shell")

# ITaskbarList3 TBPFLAG values
TBPF_NOPROGRESS = 0x0
TBPF_INDETERMINATE = 0x1
TBPF_NORMAL = 0x2
TBPF_ERROR = 0x4
TBPF_PAUSED = 0x8

_CLSCTX_INPROC_SERVER = 0x1
_COINIT_APARTMENTTHREADED = 0x2

# Guaranteed registered AppUserModelID on all Windows 10/11 systems (no MSIX required)
_POWERSHELL_AUMID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


def _is_headless_qt() -> bool:
    return (os.environ.get("QT_QPA_PLATFORM") or "").strip().lower() in ("offscreen", "minimal")


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _make_guid(d1: int, d2: int, d3: int, d4: Tuple[int, ...]) -> _GUID:
    return _GUID(d1, d2, d3, (ctypes.c_ubyte * 8)(*d4))


# CLSID_TaskbarList = {56FDF344-FD6D-11d0-958A-006097C9A090}
_CLSID_TASKBAR_LIST = _make_guid(0x56FDF344, 0xFD6D, 0x11D0, (0x95, 0x8A, 0x00, 0x60, 0x97, 0xC9, 0xA0, 0x90))
# IID_ITaskbarList3 = {EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}
_IID_ITASKBAR_LIST3 = _make_guid(0xEA1AFB91, 0x9E28, 0x4B86, (0x90, 0xE9, 0x9E, 0x9F, 0x8A, 0x5E, 0xEF, 0xAF))


def compute_taskbar_aggregate(tasks: Iterable) -> Tuple[int, int, int]:
    """
    Compute `(state_flag, completed, total)` for Windows Taskbar overlay from current tasks:
    - Active downloading tasks -> `TBPF_NORMAL` (green) with aggregate bytes/percent, or `TBPF_INDETERMINATE`.
    - Otherwise paused incomplete tasks -> `TBPF_PAUSED` (yellow) with aggregate progress.
    - Otherwise errored tasks -> `TBPF_ERROR` (red).
    - Otherwise (all finished or empty) -> `TBPF_NOPROGRESS` (cleared).
    """
    active = []
    paused = []
    errored = []
    for t in tasks:
        st = getattr(t, "status", "")
        if st == TaskStatus.DOWNLOADING:
            active.append(t)
        elif st == TaskStatus.PAUSED:
            paused.append(t)
        elif st == TaskStatus.ERROR:
            errored.append(t)

    if active:
        tot_bytes = sum(max(0, int(getattr(t, "total", 0) or 0)) for t in active)
        dl_bytes = sum(max(0, int(getattr(t, "downloaded", 0) or 0)) for t in active)
        if tot_bytes > 0:
            return TBPF_NORMAL, min(dl_bytes, tot_bytes), tot_bytes
        pcts = [float(getattr(t, "progress_percent", 0.0) or 0.0) for t in active]
        avg_pct = sum(pcts) / len(pcts)
        if avg_pct > 0.0:
            return TBPF_NORMAL, int(round(min(100.0, avg_pct) * 10)), 1000
        return TBPF_INDETERMINATE, 0, 100

    if paused:
        tot_bytes = sum(max(0, int(getattr(t, "total", 0) or 0)) for t in paused)
        dl_bytes = sum(max(0, int(getattr(t, "downloaded", 0) or 0)) for t in paused)
        if tot_bytes > 0 and dl_bytes > 0:
            return TBPF_PAUSED, min(dl_bytes, tot_bytes), tot_bytes
        pcts = [float(getattr(t, "progress_percent", 0.0) or 0.0) for t in paused if (getattr(t, "progress_percent", 0.0) or 0.0) > 0]
        if pcts:
            return TBPF_PAUSED, int(round(min(100.0, sum(pcts) / len(pcts)) * 10)), 1000
        return TBPF_PAUSED, 1, 100

    if errored:
        return TBPF_ERROR, 100, 100

    return TBPF_NOPROGRESS, 0, 100


class WindowsTaskbarProgress:
    """Lightweight ctypes COM wrapper around Windows `ITaskbarList3`."""

    def __init__(self):
        self._ptr = ctypes.c_void_p(0)
        self._vtable = None
        self._available = False
        self._com_init = False
        self._last_state: Tuple[int, int] = (-1, -1)
        self._init_com()

    def _init_com(self):
        if sys.platform != "win32" or _is_headless_qt():
            return
        try:
            ole32 = ctypes.windll.ole32
            hr_init = ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED)
            # S_OK (0) or S_FALSE (1) means we initialized; RPC_E_CHANGED_MODE (0x80010106) means Qt already did
            self._com_init = hr_init in (0, 1)

            ptr = ctypes.c_void_p(0)
            ole32.CoCreateInstance.argtypes = [
                ctypes.POINTER(_GUID),
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(_GUID),
                ctypes.POINTER(ctypes.c_void_p),
            ]
            ole32.CoCreateInstance.restype = ctypes.c_long
            hr = ole32.CoCreateInstance(
                ctypes.byref(_CLSID_TASKBAR_LIST),
                None,
                _CLSCTX_INPROC_SERVER,
                ctypes.byref(_IID_ITASKBAR_LIST3),
                ctypes.byref(ptr),
            )
            if hr != 0 or not ptr.value:
                return
            self._ptr = ptr
            # Vtable pointer is stored at *ptr
            vtbl_ptr = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            self._vtable = vtbl_ptr
            # vtable[3] = ITaskbarList::HrInit(this)
            hr_init_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl_ptr[3])
            if hr_init_fn(self._ptr) != 0:
                self.release()
                return
            self._available = True
        except Exception as e:
            log.debug("ITaskbarList3 unavailable: %s", e)
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and bool(self._ptr.value)

    def set_state(self, hwnd: int, state: int) -> bool:
        if not self.available or not hwnd:
            return False
        try:
            # vtable[10] = ITaskbarList3::SetProgressState(this, HWND, TBPFLAG)
            fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)(self._vtable[10])
            return fn(self._ptr, ctypes.c_void_p(int(hwnd)), int(state)) == 0
        except Exception:
            return False

    def set_value(self, hwnd: int, completed: int, total: int) -> bool:
        if not self.available or not hwnd:
            return False
        try:
            # vtable[9] = ITaskbarList3::SetProgressValue(this, HWND, ULONGLONG, ULONGLONG)
            fn = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64
            )(self._vtable[9])
            tot = max(1, int(total))
            comp = max(0, min(tot, int(completed)))
            return fn(self._ptr, ctypes.c_void_p(int(hwnd)), comp, tot) == 0
        except Exception:
            return False

    def update_from_tasks(self, hwnd: int, tasks: Iterable) -> Tuple[int, int, int]:
        """Compute aggregate progress from `tasks` and apply it to `hwnd` (deduplicated)."""
        state, comp, tot = compute_taskbar_aggregate(tasks)
        pct_bucket = int((comp * 200) // max(1, tot)) if tot > 0 else 0
        sig = (state, pct_bucket)
        if sig == self._last_state:
            return state, comp, tot
        self._last_state = sig
        if self.available and hwnd:
            if state in (TBPF_NORMAL, TBPF_PAUSED, TBPF_ERROR):
                self.set_value(hwnd, comp, tot)
            self.set_state(hwnd, state)
        return state, comp, tot

    def clear(self, hwnd: int) -> None:
        self._last_state = (TBPF_NOPROGRESS, 0)
        if self.available and hwnd:
            self.set_state(hwnd, TBPF_NOPROGRESS)

    def release(self) -> None:
        ptr = self._ptr
        vtbl = self._vtable
        self._available = False
        self._ptr = ctypes.c_void_p(0)
        self._vtable = None
        if ptr and ptr.value and vtbl is not None:
            try:
                # vtable[2] = IUnknown::Release(this)
                rel_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
                rel_fn(ptr)
            except Exception:
                pass
        if self._com_init and sys.platform == "win32":
            self._com_init = False
            try:
                ctypes.windll.ole32.CoUninitialize()
            except Exception:
                pass


# ==================== Native Windows 10/11 Interactive Toast ====================


def _path_to_file_uri(path: str) -> str:
    try:
        return pathlib.Path(os.path.abspath(path)).as_uri()
    except Exception:
        return ""


def build_toast_xml(
    title: str,
    message: str,
    *,
    filepath: str = "",
    open_file_label: str = "Open File",
    show_folder_label: str = "Show in Folder",
) -> str:
    """Build a valid Windows 10/11 Toast XML payload with optional Open File / Show in Folder buttons."""
    esc_title = _xml_escape((title or APP_NAME).strip()[:160])
    esc_msg = _xml_escape((message or "").strip()[:300])
    actions_xml = ""
    launch_attr = ""
    if filepath:
        file_uri = _path_to_file_uri(filepath)
        folder_path = os.path.dirname(os.path.abspath(filepath))
        folder_uri = _path_to_file_uri(folder_path) if folder_path else ""
        if file_uri:
            launch_attr = f' activationType="protocol" launch="{_xml_escape(file_uri, {chr(34): "&quot;"})}"'
        buttons = []
        if file_uri:
            buttons.append(
                f'<action content="{_xml_escape(open_file_label, {chr(34): "&quot;"})}" '
                f'activationType="protocol" arguments="{_xml_escape(file_uri, {chr(34): "&quot;"})}" />'
            )
        if folder_uri:
            buttons.append(
                f'<action content="{_xml_escape(show_folder_label, {chr(34): "&quot;"})}" '
                f'activationType="protocol" arguments="{_xml_escape(folder_uri, {chr(34): "&quot;"})}" />'
            )
        if buttons:
            actions_xml = "<actions>" + "".join(buttons) + "</actions>"

    return (
        f'<toast{launch_attr}>'
        f'<visual><binding template="ToastGeneric">'
        f'<text>{esc_title}</text>'
        f'<text>{esc_msg}</text>'
        f'</binding></visual>'
        f'{actions_xml}'
        f'</toast>'
    )


def show_native_toast(
    title: str,
    message: str,
    *,
    filepath: str = "",
    open_file_label: str = "Open File",
    show_folder_label: str = "Show in Folder",
    on_fallback=None,
) -> bool:
    """
    Display a native Windows 10/11 interactive Toast notification asynchronously.
    Returns True if dispatched to Windows Toast API, or False (invoking optional `on_fallback()`)
    when unavailable or running headless/non-Windows.
    """
    if sys.platform != "win32" or _is_headless_qt():
        if callable(on_fallback):
            on_fallback()
        return False

    xml_text = build_toast_xml(
        title,
        message,
        filepath=filepath if (filepath and os.path.exists(filepath)) else "",
        open_file_label=open_file_label,
        show_folder_label=show_folder_label,
    )
    xml_b64 = base64.b64encode(xml_text.encode("utf-8")).decode("ascii")
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime]|Out-Null;"
        f"$raw=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{xml_b64}'));"
        "$xml=New-Object Windows.Data.Xml.Dom.XmlDocument;"
        "$xml.LoadXml($raw);"
        "$toast=New-Object Windows.UI.Notifications.ToastNotification $xml;"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{_POWERSHELL_AUMID}').Show($toast);"
    )
    enc_cmd = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")

    def _run():
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc_cmd],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
                creationflags=flags,
            )
            if res.returncode != 0 and callable(on_fallback):
                on_fallback()
        except Exception:
            if callable(on_fallback):
                on_fallback()

    threading.Thread(target=_run, daemon=True, name="CAA-WinToast").start()
    return True
