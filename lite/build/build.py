#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-command Windows build script for CAA Downloader Lite (PyInstaller + Inno Setup)."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Optional

BUILD_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BUILD_DIR)
SPEC_PATH = os.path.join(BUILD_DIR, "caa_downloader_lite.spec")
ISS_PATH = os.path.join(BUILD_DIR, "installer.iss")
VERSION_INFO_PATH = os.path.join(BUILD_DIR, "version_info.txt")
WORK_DIR = os.path.join(BUILD_DIR, "work")
OUTPUT_DIR = os.path.join(BUILD_DIR, "output")
DIST_ROOT = os.path.join(ROOT_DIR, "dist")
DIST_APP_DIR = os.path.join(DIST_ROOT, "CAA Downloader Lite")


def read_app_version() -> str:
    txt = open(os.path.join(ROOT_DIR, "caa_downloader", "constants.py"), "r", encoding="utf-8").read()
    m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', txt)
    return m.group(1).strip() if m else "2.2.0"


def sync_version_info(version_str: str) -> None:
    parts = [int(p) for p in re.findall(r"\d+", version_str)[:4]]
    while len(parts) < 4:
        parts.append(0)
    vtup = tuple(parts)
    vdot = ".".join(str(x) for x in vtup)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={vtup}, prodvers={vtup}, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "CAA"),
      StringStruct("FileDescription", "CAA Downloader Lite — Open-Source Download Manager"),
      StringStruct("FileVersion", "{vdot}"),
      StringStruct("InternalName", "CAA Downloader Lite"),
      StringStruct("LegalCopyright", "Copyright (C) CAA"),
      StringStruct("OriginalFilename", "CAA Downloader Lite.exe"),
      StringStruct("ProductName", "CAA Downloader Lite"),
      StringStruct("ProductVersion", "{version_str}"),
    ])]),
    VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
  ],
)
"""
    with open(VERSION_INFO_PATH, "w", encoding="utf-8") as f:
        f.write(content)


def find_iscc(explicit_path: Optional[str] = None) -> Optional[str]:
    for c in (
        explicit_path,
        shutil.which("ISCC"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ):
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-installer", action="store_true")
    ap.add_argument("--iscc", default=None)
    args = ap.parse_args()

    t0 = time.monotonic()
    version = read_app_version()
    print(f"=== Building CAA Downloader Lite v{version} ===")
    sync_version_info(version)

    for d in (WORK_DIR, DIST_APP_DIR, OUTPUT_DIR):
        if os.path.isdir(d):
            shutil.rmtree(d)
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    rc = subprocess.call(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--workpath", WORK_DIR, "--distpath", DIST_ROOT, SPEC_PATH],
        cwd=ROOT_DIR,
    )
    if rc != 0:
        return rc

    if args.skip_installer:
        return 0
    iscc = find_iscc(args.iscc)
    if not iscc:
        print("WARNING: Inno Setup (ISCC.exe) not found.")
        return 0
    rc2 = subprocess.call([iscc, f"/DMyAppVersion={version}", ISS_PATH], cwd=BUILD_DIR)
    if rc2 != 0:
        return rc2
    setup_exe = os.path.join(OUTPUT_DIR, "CAA_Downloader_Lite_Setup.exe")
    print(f"LITE BUILD COMPLETE in {time.monotonic() - t0:.1f}s -> {setup_exe} ({os.path.getsize(setup_exe)/(1024*1024):.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
