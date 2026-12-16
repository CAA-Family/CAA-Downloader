# -*- coding: utf-8 -*-
"""Unified base class and Qt signal contract for all download engine workers."""

from PySide6 import QtCore


class BaseDownloadWorker(QtCore.QThread):
    sig_progress = QtCore.Signal(str, dict)         # task_id, progress dict
    sig_meta = QtCore.Signal(str, dict)             # task_id, metadata dict
    sig_file = QtCore.Signal(str, str)              # task_id, active/temp filepath
    sig_done = QtCore.Signal(str, str)              # task_id, final filepath
    sig_error = QtCore.Signal(str, str)             # task_id, human-readable error ("canceled" sentinel)
    sig_bot = QtCore.Signal(str, str)               # task_id, reason (YouTube bot verification ONLY)
    sig_fallback_media = QtCore.Signal(str)         # task_id: direct HTTP probe saw HTML -> hand off to media engine
    sig_log = QtCore.Signal(str, str)               # task_id, diagnostic log message

    PROGRESS_INTERVAL = 0.2  # seconds between UI progress emits (~5 Hz)
