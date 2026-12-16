#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CAA Downloader Lite — Open-Source Multi-Connection Download Manager."""

import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from caa_downloader.app import main

if __name__ == "__main__":
    raise SystemExit(main())
