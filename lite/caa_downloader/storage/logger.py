# -*- coding: utf-8 -*-
"""Rotating file logger for CAA Downloader."""

import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional

from caa_downloader.paths import ensure_dir, platform_config_dir

_ROOT_LOGGER_NAME = "caa_downloader"
_CURRENT_LOG_PATH: Optional[str] = None


def setup_logging(base_dir: Optional[str] = None, level: int = logging.INFO) -> str:
    """Configure a UTF-8 rotating file logger under <base_dir>/logs/caa.log."""
    global _CURRENT_LOG_PATH
    cfg_dir = base_dir or platform_config_dir()
    logs_dir = ensure_dir(os.path.join(cfg_dir, "logs"))
    log_path = os.path.join(logs_dir, "caa.log")

    logger = logging.getLogger(_ROOT_LOGGER_NAME)
    logger.setLevel(level)

    if _CURRENT_LOG_PATH and os.path.normcase(os.path.abspath(_CURRENT_LOG_PATH)) == os.path.normcase(os.path.abspath(log_path)):
        if logger.handlers:
            return log_path

    # Re-configure cleanly (e.g. if APPDATA changed in tests)
    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass

    handler = RotatingFileHandler(
        log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.propagate = False
    _CURRENT_LOG_PATH = log_path
    return log_path


def get_logger(name: str = "") -> logging.Logger:
    if not name or name == _ROOT_LOGGER_NAME:
        return logging.getLogger(_ROOT_LOGGER_NAME)
    if name.startswith(_ROOT_LOGGER_NAME + "."):
        return logging.getLogger(name)
    return logging.getLogger(f"{_ROOT_LOGGER_NAME}.{name}")


def current_log_dir() -> str:
    if _CURRENT_LOG_PATH:
        return os.path.dirname(_CURRENT_LOG_PATH)
    return ensure_dir(os.path.join(platform_config_dir(), "logs"))
