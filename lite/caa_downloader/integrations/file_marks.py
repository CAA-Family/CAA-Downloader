# -*- coding: utf-8 -*-
"""Marks put on finished files: "downloaded from the Internet" (Windows) and the server's file date."""

import os
import sys
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit


def _origin_and_path(url: str) -> str:
    """The address without credentials, query or fragment, because those often carry secrets."""
    try:
        sp = urlsplit(str(url or ""))
    except ValueError:
        return ""
    if sp.scheme.lower() not in ("http", "https") or not sp.hostname:
        return ""
    host = f"[{sp.hostname}]" if ":" in sp.hostname else sp.hostname
    return f"{sp.scheme}://{host}{f':{sp.port}' if sp.port else ''}{sp.path}"


def mark_of_the_web(path: str, url: str = "", *, force: bool = False) -> bool:
    """
    Write the Zone.Identifier stream browsers write, so that SmartScreen and Office check the file.
    File systems without alternate streams (FAT, network drives) simply stay unmarked.
    """
    if (sys.platform != "win32" and not force) or not os.path.isfile(path):
        return False
    lines = ["[ZoneTransfer]", "ZoneId=3"]
    src = _origin_and_path(url)
    if src:
        lines.append(f"HostUrl={src}")
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="utf-8", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")
        return True
    except OSError:
        return False


def apply_server_time(path: str, last_modified: str) -> bool:
    """Set the file's modification date to the server's Last-Modified value."""
    try:
        ts = parsedate_to_datetime(str(last_modified or "")).timestamp()
        if ts <= 0:
            return False
        os.utime(path, (ts, ts))
        return True
    except (TypeError, ValueError, OverflowError, OSError):
        return False
