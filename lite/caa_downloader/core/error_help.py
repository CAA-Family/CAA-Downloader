# -*- coding: utf-8 -*-
"""Plain-language explanations for download errors, web-page detection and a shareable error report."""

import os
import platform
import re
from typing import Dict, Tuple

from caa_downloader.utils import redact_url_secrets


def tr(text: str) -> str:
    """Marks a string for translation; dialogs translate it when they show it."""
    return text


# code -> (what happened, what to do, suggested action)
_HELP: Dict[str, Tuple[str, str, str]] = {
    "401": (tr("The site asks for a username and password."),
            tr("Sign in to the site in your browser and send the link from there again."), "refresh"),
    "403": (tr("The server refused this link."),
            tr("The link has probably expired or needs you to be signed in. Get a new link from the site and use Refresh Download Address."),
            "refresh"),
    "404": (tr("The file is no longer at this address."),
            tr("Open the download page again and copy the current link."), "refresh"),
    "416": (tr("The server could not continue from the saved position."),
            tr("The file on the server has probably changed. Start the download again."), "retry"),
    "429": (tr("The server says there are too many requests."),
            tr("Wait a few minutes and use fewer connections for this download."), "retry"),
    "5xx": (tr("The server has a temporary problem."), tr("Try again in a few minutes."), "retry"),
    "timeout": (tr("The server did not answer in time."),
                tr("Check your connection or proxy, then try again."), "retry"),
    "network": (tr("The connection to the server failed."),
                tr("Check your connection or proxy, then try again."), "retry"),
    "ssl": (tr("A secure connection could not be made."),
            tr("Check the date and time of this computer and your proxy or VPN."), "retry"),
    "cookies": (tr("The cookies of the browser could not be read"),
                tr("Chrome and Edge do not let other programs read their cookies. Use the browser extension, Firefox or a cookies file."),
                "retry"),
    "disk": (tr("There is not enough free disk space."),
             tr("Free some space or choose another folder, then resume."), "folder"),
    "html_page": (tr("The server sent a web page instead of the file."),
                  tr("It is usually a sign-in or error page. Sign in to the site and use Refresh Download Address."), "refresh"),
    "stalled": (tr("The download stopped receiving data."),
                tr("Check your connection or proxy, then try again."), "retry"),
}

_NETWORK_RE = re.compile(
    r"connecterror|connection attempts failed|getaddrinfo|name or service|nodename nor|network is unreachable|"
    r"no route to host|readerror|remoteprotocolerror|connection reset|connection aborted|proxyerror|writeerror|"
    r"winerror 10(?:0[56][0-9]|06[0-9])|winerror 1100[0-9]", re.I)
_TIMEOUT_RE = re.compile(r"timed? ?out|timeout", re.I)


def classify_error(message: str, code: str = "") -> str:
    """Return a key of the help table, or "" when the message has no better explanation."""
    if code in _HELP:
        return code
    msg = str(message or "")
    m = re.search(r"\bHTTP(?: Error)? (\d{3})\b", msg)
    if m:
        status = m.group(1)
        if status in _HELP:
            return status
        return "404" if status == "410" else ("5xx" if status.startswith("5") else "")
    low = msg.lower()
    if low.startswith("the cookies of the browser could not be read"):
        return "cookies"
    if "disk space" in low or "no space left" in low or "errno 28" in low:
        return "disk"
    if "certificate" in low or "ssl" in low:
        return "ssl"
    if _TIMEOUT_RE.search(low):
        return "timeout"
    return "network" if _NETWORK_RE.search(low) else ""


def explain_error(message: str, code: str = "") -> Tuple[str, str, str]:
    """(what happened, what to do, action) in English; empty strings when there is nothing useful to add."""
    return _HELP.get(classify_error(message, code), ("", "", ""))


def is_network_error(message: str) -> bool:
    return classify_error(message) in ("network", "timeout")


# Files of these types can never be an HTML document
_NEVER_HTML_EXTS = frozenset(
    ".zip .rar .7z .tar .gz .xz .bz2 .tgz .exe .msi .iso .img .apk .dmg .deb .rpm .bin .cab .jar .appimage .pkg "
    ".mp4 .mkv .avi .mov .webm .flv .m4v .mp3 .m4a .flac .wav .ogg .opus .aac "
    ".pdf .epub .docx .xlsx .pptx .jpg .jpeg .png .gif .webp .psd .ttf .otf .dll".split())
_HTML_START_RE = re.compile(rb"^(?:\xef\xbb\xbf)?\s*(?:<!--.*?-->\s*)*<(?:!doctype\s+html|html|head|body)\b", re.I | re.S)


def is_html_instead_of_file(path: str) -> bool:
    """True when a file whose type is never HTML starts like a web page (a login or error page was saved)."""
    if os.path.splitext(path or "")[1].lower() not in _NEVER_HTML_EXTS:
        return False
    try:
        with open(path, "rb") as f:
            return bool(_HTML_START_RE.match(f.read(2048)))
    except OSError:
        return False


_SECRET_LINE_RE = re.compile(r"(?i)\b(cookie|authorization|token|password|proxy-authorization)\b\s*[:=]\s*\S.*")
_URL_RE = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s'\"<>()]+", re.I)


def build_error_report(task, app_name: str, app_version: str) -> str:
    """Text for a bug report: no query strings, credentials, cookies or user folder names."""
    def clean(text: str) -> str:
        text = _URL_RE.sub(lambda m: redact_url_secrets(m.group(0)).split("?", 1)[0], str(text or ""))
        text = _SECRET_LINE_RE.sub(lambda m: f"{m.group(1)}: ***", text)
        home = os.path.expanduser("~")
        return re.sub(re.escape(home), "~", text, flags=re.I) if len(home) > 3 else text

    lines = [
        f"{app_name} {app_version} | {platform.system()} {platform.release()}",
        f"Status: {task.status}  Code: {task.error_code or '-'}  Engine: {task.engine or '-'}",
        f"URL: {clean(task.url)}",
        f"Error: {clean(task.error_message) or '-'}",
        f"Progress: {task.downloaded} / {task.total} bytes, resume supported: {'yes' if task.accept_ranges else 'no'}",
        "Log:",
    ]
    lines += ["  " + clean(line) for line in task.connection_log[-40:]]
    return "\n".join(lines)
