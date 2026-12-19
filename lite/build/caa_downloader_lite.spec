# -*- mode: python ; coding: utf-8 -*-
"""Slim PyInstaller --onedir spec for CAA Downloader Lite (zero heavy media dependencies)."""

import glob
import os
import shutil
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))
ROOT_DIR = os.path.dirname(SPEC_DIR)
ICON_PATH = os.path.join(SPEC_DIR, "app_icon.ico")
if not os.path.isfile(ICON_PATH):
    ICON_PATH = os.path.join(ROOT_DIR, "icon.ico")
VERSION_FILE = os.path.join(SPEC_DIR, "version_info.txt")

EXCLUDES = [
    "PySide6.QtWebEngine", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel", "PySide6.QtWebSockets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras", "PySide6.Qt3DAnimation", "PySide6.QtQuick", "PySide6.QtQuick3D",
    "PySide6.QtQuickControls2", "PySide6.QtQuickWidgets", "PySide6.QtQml",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtCharts",
    "PySide6.QtGraphs", "PySide6.QtDataVisualization", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtLocation", "PySide6.QtPositioning",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtPrintSupport",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSpatialAudio",
    "PySide6.QtStateMachine", "PySide6.QtTextToSpeech", "PySide6.QtVirtualKeyboard",
    "tkinter", "_tkinter", "matplotlib", "numpy", "scipy", "pandas", "pytest",
]

HIDDEN_IMPORTS = sorted(set(
    collect_submodules("caa_downloader")
    + [
        "caa_downloader.i18n.fa",
        "caa_downloader.i18n.tr",
        "caa_downloader.i18n.az",
        "httpx", "httpcore", "h11", "h2", "hpack", "hyperframe", "anyio", "socksio", "certifi", "idna", "sniffio",
        "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtSvg", "PySide6.QtNetwork",
    ]
))

DATAS = []
try:
    DATAS += collect_data_files("certifi")
except Exception:
    pass

BINARIES = []
try:
    import PySide6 as _PySide6
    _pyside_dir = os.path.dirname(_PySide6.__file__)
    for _rel_dir, _pattern in (
        (".", "Qt6Svg*.dll"),
        (os.path.join("plugins", "imageformats"), "qsvg*.*"),
        (os.path.join("plugins", "iconengines"), "qsvgicon*.*"),
    ):
        _src_dir = os.path.join(_pyside_dir, _rel_dir)
        for _hit in glob.glob(os.path.join(_src_dir, _pattern)):
            if os.path.isfile(_hit):
                _dst = os.path.join("PySide6", _rel_dir) if _rel_dir != "." else "PySide6"
                BINARIES.append((_hit, _dst))
except Exception:
    pass

a_gui = Analysis(
    [os.path.join(ROOT_DIR, "CAA Downloader Lite.py")],
    pathex=[ROOT_DIR],
    binaries=BINARIES,
    datas=DATAS,
    hiddenimports=HIDDEN_IMPORTS,
    excludes=EXCLUDES,
    noarchive=False,
)
_PRUNE_QT_BINARIES = frozenset({
    "opengl32sw.dll", "qt6quick.dll", "qt6qml.dll", "qt6qmlmeta.dll",
    "qt6qmlmodels.dll", "qt6qmlworkerscript.dll", "qt6pdf.dll", "qt6opengl.dll", "qt6openglwidgets.dll",
})
a_gui.binaries = [
    entry for entry in a_gui.binaries
    if os.path.basename(entry[0]).lower() not in _PRUNE_QT_BINARIES
    and os.path.basename(entry[1]).lower() not in _PRUNE_QT_BINARIES
]
pyz_gui = PYZ(a_gui.pure)
exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name="CAA Downloader Lite",
    console=False,
    icon=ICON_PATH if os.path.isfile(ICON_PATH) else None,
    version=VERSION_FILE if os.path.isfile(VERSION_FILE) else None,
)

a_nh = Analysis(
    [os.path.join(ROOT_DIR, "caa_native_host_main.py")],
    pathex=[ROOT_DIR],
    binaries=[],
    datas=[],
    hiddenimports=[
        "caa_downloader.constants",
        "caa_downloader.paths",
        "caa_downloader.storage.secret_vault",
        "caa_downloader.integrations.native_host",
    ],
    excludes=EXCLUDES + ["PySide6", "httpx"],
    noarchive=False,
)
pyz_nh = PYZ(a_nh.pure)
exe_nh = EXE(
    pyz_nh,
    a_nh.scripts,
    [],
    exclude_binaries=True,
    name="caa_native_host",
    console=True,
    icon=ICON_PATH if os.path.isfile(ICON_PATH) else None,
)

coll = COLLECT(
    exe_gui, a_gui.binaries, a_gui.datas,
    exe_nh, a_nh.binaries, a_nh.datas,
    strip=False, upx=False, name="CAA Downloader Lite",
)

out_root = os.path.join(DISTPATH, "CAA Downloader Lite")
os.makedirs(out_root, exist_ok=True)
if os.path.isfile(ICON_PATH):
    shutil.copy2(ICON_PATH, os.path.join(out_root, "icon.ico"))
ext_src = os.path.join(ROOT_DIR, "browser_extension")
ext_dst = os.path.join(out_root, "browser_extension")
if os.path.isdir(ext_src):
    if os.path.isdir(ext_dst):
        shutil.rmtree(ext_dst)
    shutil.copytree(ext_src, ext_dst)
