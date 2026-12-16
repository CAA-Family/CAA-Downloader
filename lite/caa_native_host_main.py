#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Lightweight console-subsystem Native Messaging Host entry point for compiled Windows builds.
Bundled into the same PyInstaller --onedir folder as `CAA Downloader.exe` so Chrome, Edge,
Brave, Opera, Vivaldi, and Firefox get a guaranteed binary stdin/stdout pipe with zero Python
dependency and zero console flash (browsers spawn Native Messaging Hosts hidden automatically).
"""

import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, "frozen", False) and _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from caa_downloader.integrations.native_host import run_native_host_stdio


if __name__ == "__main__":
    raise SystemExit(run_native_host_stdio())
