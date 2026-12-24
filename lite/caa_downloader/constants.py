# -*- coding: utf-8 -*-
"""Application-wide constants and category definitions for CAA Downloader Lite."""

APP_NAME = "CAA Downloader Lite"
APP_ORG = "CAA"
APP_VERSION = "2.6.1"

APP_GITHUB_URL = "https://github.com/CAA-Family/CAA-Downloader"
# Public half of the key that signs updates; empty = the program only opens the download page
UPDATE_PUBLIC_KEY = ""
UPDATE_EDITION = "lite"
APP_FULL_URL = "https://github.com/CAA-Family/CAA-Downloader/releases"
APP_TELEGRAM_URL = "https://t.me/CAA_Family"
APP_SUPPORT_URL = "https://t.me/CAA_Light"
APP_PORTFOLIO_URL = "https://moein-light.cv"
APP_LINKS_URL = "https://tg.moein-light.cv"

HISTORY_CAP = 1000

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

COLOR_ACCENT = "#0D9488"
COLOR_SUCCESS = "#10B981"
COLOR_WARNING = "#F59E0B"
COLOR_DANGER = "#EF4444"
COLOR_IDLE = "#64748B"

FILE_CATEGORIES = {
    "video": (
        ".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v", ".ts", ".wmv", ".mpg", ".mpeg",
        ".mp3", ".m4a", ".opus", ".aac", ".flac", ".wav", ".ogg", ".wma",
    ),
    "compressed": (
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst", ".tgz", ".tbz2",
        ".iso", ".img", ".cab", ".lz4",
    ),
    "software": (
        ".exe", ".msi", ".msix", ".appx", ".apk", ".apkm", ".xapk", ".dmg", ".pkg",
        ".deb", ".rpm", ".bat", ".cmd", ".ps1", ".appimage", ".bin", ".run",
    ),
    "documents": (
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods",
        ".txt", ".rtf", ".csv", ".md", ".epub", ".mobi", ".srt", ".vtt", ".ass",
    ),
}

DIRECT_FILE_EXTENSIONS = (
    set(FILE_CATEGORIES["compressed"])
    | set(FILE_CATEGORIES["software"])
    | set(FILE_CATEGORIES["documents"])
    | set(FILE_CATEGORIES["video"])
    | {
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tiff", ".ico", ".psd",
        ".dll", ".so", ".dylib", ".whl", ".jar", ".nupkg", ".vsix", ".crx", ".xpi",
        ".vmdk", ".vhd", ".vhdx", ".qcow2", ".ova", ".ovf", ".torrent", ".rom",
    }
)

CATEGORY_ICON = {
    "video": "video",
    "compressed": "zip",
    "software": "app",
    "documents": "doc",
    "other": "file",
}

CATEGORY_COLOR = {
    "video": "#A78BFA",
    "compressed": "#FBBF24",
    "software": "#2DD4BF",
    "documents": "#60A5FA",
    "other": "#94A3B8",
}

COL_SPEED_W = 92
COL_ETA_W = 84
COL_SIZE_W = 128
COL_ACTIONS_W = 104
