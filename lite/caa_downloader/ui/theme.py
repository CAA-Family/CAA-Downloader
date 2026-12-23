# -*- coding: utf-8 -*-
"""
2-Theme Engine for CAA Downloader Lite:
- Frosted Daylight (default light theme with Windows 11 Mica/Acrylic titlebar support)
- Modern Carbon (neutral dark charcoal theme)
Zero-restart live switching with safe Windows DWM sync and zero QGraphicsDropShadowEffect stalls.
"""

import sys
import weakref
from typing import Dict, Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets
try:
    from shiboken6 import isValid as _shiboken_is_valid
except Exception:
    _shiboken_is_valid = None

from caa_downloader.constants import COLOR_DANGER, COLOR_IDLE, COLOR_SUCCESS, COLOR_WARNING

THEME_ORDER: Tuple[str, ...] = ("frosted_daylight", "modern_carbon")

THEME_META: Dict[str, Dict[str, str]] = {
    "frosted_daylight": {
        "label": "Frosted Daylight",
        "desc": "Bright frosted glass with Windows Mica/Acrylic blur",
        "mode": "light",
    },
    "modern_carbon": {
        "label": "Modern Carbon",
        "desc": "Neutral charcoal dark with crisp contrast",
        "mode": "dark",
    },
}

THEMES: Dict[str, Dict[str, str]] = {
    "frosted_daylight": {
        "name": "frosted_daylight",
        "mode": "light",
        "backdrop": "acrylic",
        "bg": "#F1F4F8",
        "bg_grad": "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #EDF1F7, stop:1 #F4F7FB)",
        "surface": "rgba(255,255,255,0.78)",
        "surface_solid": "#F8FAFC",
        "elevated": "#FFFFFF",
        "card_hover": "#F8FAFC",
        "input": "#FFFFFF",
        "search_bg": "rgba(255,255,255,0.88)",
        "search_border": "#CBD5E1",
        "border": "#E2E8F0",
        "border_solid": "#CBD5E1",
        "title": "#0F172A",
        "text": "#0F172A",
        "muted": "#64748B",
        "status_fg": "#334155",
        "hover_surface": "#E9EEF5",
        "pressed": "#DCE4F0",
        "progress_accent": "#2563EB",
        "success": "#059669",
        "warning": "#D97706",
        "danger": "#DC2626",
        "idle": "#94A3B8",
        "danger_soft": "rgba(220,38,38,0.11)",
        "glass": "rgba(15,23,42,0.035)",
        "glass_card": "#FFFFFF",
        "glass_hover": "rgba(15,23,42,0.055)",
        "glass_border": "#E2E8F0",
        "hairline": "#E2E8F0",
        "tool_bg": "rgba(255,255,255,0.84)",
        "tool_border": "#DCE4EE",
        "header_bg": "rgba(255,255,255,0.78)",
        "seg_bar_bg": "#E7ECF3",
        "icon_fg": "#475569",
        "icon_tile_fg": "#334155",
        "scrollbar": "#C4CEDC",
        "titlebar_hex": "#F1F4F8",
        "titlebar_text_hex": "#0F172A",
        "preview_bg": "#F1F4F8",
        "preview_side": "#FFFFFF",
        "preview_card": "#FFFFFF",
        "accent": "#0D9488",
        "accent2": "#0F766E",
        "accent_hover": "#0F766E",
        "accent_pressed": "#115E59",
        "accent_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #14B8A6, stop:1 #0D9488)",
        "accent_grad_hover": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0D9488, stop:1 #0F766E)",
        "accent_soft": "rgba(13,148,136,0.13)",
        "accent_border": "rgba(13,148,136,0.42)",
        "side_active_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(13,148,136,0.18), stop:1 rgba(20,184,166,0.09))",
        "side_active_border": "rgba(13,148,136,0.38)",
        "side_active_text": "#0F766E",
        "icon_active": "#0F766E",
        "row_selected": "#E6F7F5",
        "row_selected_border": "#0D9488",
        "tool_hover_bg": "rgba(13,148,136,0.09)",
        "tool_hover_border": "rgba(13,148,136,0.40)",
        "spark": "#0D9488",
        "badge_light_fg": "#B45309",
        "badge_dark_fg": "#4F46E5",
    },
    "modern_carbon": {
        "name": "modern_carbon",
        "mode": "dark",
        "backdrop": "none",
        "bg": "#16181D",
        "bg_grad": "#16181D",
        "surface": "#1D2026",
        "surface_solid": "#1D2026",
        "elevated": "#23272F",
        "card_hover": "#2A2F39",
        "input": "#181B20",
        "search_bg": "#181B20",
        "search_border": "rgba(255,255,255,0.10)",
        "border": "rgba(255,255,255,0.06)",
        "border_solid": "#363B46",
        "title": "#F3F4F6",
        "text": "#E5E7EB",
        "muted": "#9CA3AF",
        "status_fg": "#D1D5DB",
        "hover_surface": "#2A2F39",
        "pressed": "#1A1D23",
        "progress_accent": "#3B82F6",
        "success": "#10B981",
        "warning": "#F59E0B",
        "danger": "#F87171",
        "idle": "#6B7280",
        "danger_soft": "rgba(248,113,113,0.16)",
        "glass": "rgba(255,255,255,0.04)",
        "glass_card": "#23272F",
        "glass_hover": "rgba(255,255,255,0.07)",
        "glass_border": "rgba(255,255,255,0.06)",
        "hairline": "rgba(255,255,255,0.06)",
        "tool_bg": "rgba(255,255,255,0.045)",
        "tool_border": "rgba(255,255,255,0.08)",
        "header_bg": "rgba(29,32,38,0.92)",
        "seg_bar_bg": "#181B20",
        "icon_fg": "#D1D5DB",
        "icon_tile_fg": "#E5E7EB",
        "scrollbar": "#383E4A",
        "titlebar_hex": "#1D2026",
        "titlebar_text_hex": "#F3F4F6",
        "preview_bg": "#16181D",
        "preview_side": "#1D2026",
        "preview_card": "#23272F",
        "accent": "#10B981",
        "accent2": "#34D399",
        "accent_hover": "#059669",
        "accent_pressed": "#047857",
        "accent_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #10B981, stop:1 #059669)",
        "accent_grad_hover": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #34D399, stop:1 #10B981)",
        "accent_soft": "rgba(16,185,129,0.20)",
        "accent_border": "rgba(52,211,153,0.46)",
        "side_active_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(16,185,129,0.28), stop:1 rgba(52,211,153,0.14))",
        "side_active_border": "rgba(52,211,153,0.46)",
        "side_active_text": "#ECFDF5",
        "icon_active": "#34D399",
        "row_selected": "#1D322D",
        "row_selected_border": "#34D399",
        "tool_hover_bg": "rgba(16,185,129,0.14)",
        "tool_hover_border": "rgba(52,211,153,0.46)",
        "spark": "#10B981",
        "badge_light_fg": "#FBBF24",
        "badge_dark_fg": "#A5B4FC",
    },
}

from caa_downloader.ui.accessibility import improve_contrast


def _is_widget_alive(widget) -> bool:
    if widget is None:
        return False
    if _shiboken_is_valid is not None:
        try:
            return bool(_shiboken_is_valid(widget))
        except Exception:
            return False
    return True


def resolve_theme_id(theme: Optional[str]) -> str:
    key = (theme or "").strip().lower()
    if key in ("dark", "carbon", "modern_carbon"):
        return "modern_carbon"
    return "frosted_daylight"


def compose_tokens(theme: Optional[str]) -> Dict[str, str]:
    tokens = dict(THEMES[resolve_theme_id(theme)])
    improve_contrast(tokens)
    return tokens


_ACTIVE_THEME_ID = "frosted_daylight"
_ACTIVE_TOKENS = compose_tokens(_ACTIVE_THEME_ID)
_THEME_APPLIED_ONCE = False
_STYLE_INSTALLED_APP_ID = 0
_APPLYING_THEME = False
_IN_DWM_APPLY = False
_DWM_FILTER = None


def current_theme_id() -> str:
    return _ACTIVE_THEME_ID


def current_tokens() -> dict:
    return _ACTIVE_TOKENS


def is_dark_theme() -> bool:
    return _ACTIVE_TOKENS.get("mode", "light") == "dark"


def status_color(status: str) -> str:
    t = current_tokens()
    return {
        "downloading": t.get("progress_accent", "#2563EB"),
        "completed": t.get("success", COLOR_SUCCESS),
        "paused": t.get("warning", COLOR_WARNING),
        "error": t.get("danger", COLOR_DANGER),
        "queued": t.get("idle", COLOR_IDLE),
        "canceled": t.get("idle", COLOR_IDLE),
    }.get(status, COLOR_IDLE)


def apply_card_shadow(widget: QtWidgets.QWidget):
    if _is_widget_alive(widget) and widget.graphicsEffect() is not None:
        widget.setGraphicsEffect(None)


def _hex_to_colorref(hex_color: str) -> int:
    c = QtGui.QColor(hex_color)
    return (c.blue() << 16) | (c.green() << 8) | c.red()


def _win_build_number() -> int:
    if sys.platform != "win32":
        return 0
    try:
        return int(sys.getwindowsversion().build)
    except Exception:
        return 0


def _is_decorated_top_window(widget: QtWidgets.QWidget) -> bool:
    if not _is_widget_alive(widget) or not widget.isWindow():
        return False
    if widget.windowType() not in (QtCore.Qt.Window, QtCore.Qt.Dialog):
        return False
    return not bool(widget.windowFlags() & QtCore.Qt.FramelessWindowHint)


def apply_windows_titlebar(widget: QtWidgets.QWidget, tokens: Optional[dict] = None):
    global _IN_DWM_APPLY
    if _IN_DWM_APPLY or sys.platform != "win32" or not _is_decorated_top_window(widget):
        return
    if not widget.isVisible() or not widget.testAttribute(QtCore.Qt.WA_WState_Created):
        return
    t = tokens or current_tokens()
    build = _win_build_number()
    want_acrylic = t.get("backdrop") == "acrylic" and build >= 22621
    sig = (t.get("mode", "light"), want_acrylic, t.get("titlebar_hex", ""), t.get("titlebar_text_hex", ""))
    if getattr(widget, "_caa_dwm_sig", None) == sig:
        return
    _IN_DWM_APPLY = True
    try:
        app = QtWidgets.QApplication.instance()
        if app is not None and app.platformName().lower() != "windows":
            return
        hwnd = int(widget.winId())
        if not hwnd:
            return
        import ctypes
        if not ctypes.windll.user32.IsWindow(hwnd):
            return
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1 if t.get("mode") == "dark" else 0)
        for attr in (20, 19):
            try:
                dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))
            except Exception:
                pass
        if build >= 22621:
            prev_sig = getattr(widget, "_caa_dwm_sig", None)
            if (prev_sig[1] if prev_sig else None) != want_acrylic:
                try:
                    backdrop = ctypes.c_int(3 if want_acrylic else 1)
                    dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
                except Exception:
                    pass
        cap = ctypes.c_uint32(0xFFFFFFFF if want_acrylic else _hex_to_colorref(t["titlebar_hex"]))
        txt = ctypes.c_uint32(_hex_to_colorref(t["titlebar_text_hex"]))
        for attr, val in ((35, cap), (36, txt)):
            try:
                dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
            except Exception:
                pass
        widget._caa_dwm_sig = sig
    except Exception:
        pass
    finally:
        _IN_DWM_APPLY = False


class _DwmTitlebarFilter(QtCore.QObject):
    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Show and isinstance(obj, QtWidgets.QWidget) and _is_decorated_top_window(obj):
            ref = weakref.ref(obj)
            QtCore.QTimer.singleShot(0, lambda r=ref: self._apply_deferred(r))
        return False

    @staticmethod
    def _apply_deferred(ref):
        w = ref()
        if w is not None and _is_widget_alive(w) and w.isVisible():
            apply_windows_titlebar(w)


class ModernStyle(QtWidgets.QProxyStyle):
    def __init__(self):
        super().__init__("Fusion")


QSS_TEMPLATE = """
QWidget {
  font-family: 'Vazirmatn', 'Segoe UI Variable', 'Segoe UI', Arial, sans-serif;
  background-color: @bg@; color: @text@; font-size: 13px;
}
QLabel, QCheckBox, QRadioButton { background: transparent; }
QLabel#HintLabel { color: @muted@; font-size: 11px; }
QLabel#TitleLabel { font-size: 13px; font-weight: 600; color: @title@; }
QLabel#MetaLabel { color: @muted@; font-size: 11px; }
QLabel#PageTitle { font-size: 19px; font-weight: 700; color: @title@; }
QLabel#SectionTitle { font-size: 14px; font-weight: 700; color: @title@; }
QLabel#BigStat { font-size: 20px; font-weight: 600; color: @title@; }

QFrame#Card, QFrame#SettingsCard {
  background-color: @glass_card@; border: 1px solid @glass_border@; border-radius: 14px;
}
QFrame#Card QLabel, QFrame#SettingsCard QLabel { background: transparent; }
QFrame#VSep { background-color: @hairline@; max-width: 1px; min-width: 1px; border: none; }
QFrame#HSep { background-color: @hairline@; max-height: 1px; min-height: 1px; border: none; }

QFrame#TopBar { background-color: @surface@; border: none; border-bottom: 1px solid @hairline@; }
QToolButton#LabeledToolBtn {
  background-color: @tool_bg@; color: @text@;
  border: 1px solid @tool_border@; border-radius: 11px;
  padding: 5px 7px 4px 7px; font-size: 10.5px; font-weight: 600;
}
QToolButton#LabeledToolBtn:hover {
  background-color: @tool_hover_bg@; border-color: @tool_hover_border@; color: @title@;
}
QToolButton#LabeledToolBtn[queue_active="true"] {
  background-color: rgba(16,185,129,0.14); border-color: rgba(16,185,129,0.44);
}
QToolButton#LabeledToolBtn[queue_active="false"] {
  background-color: rgba(245,158,11,0.14); border-color: rgba(245,158,11,0.44);
}

QLineEdit#SearchBox {
  background-color: @search_bg@; color: @text@; border: 1px solid @search_border@; border-radius: 20px;
  padding: 0px 14px; min-width: 210px; min-height: 38px; max-height: 38px; font-size: 13px;
}
QLineEdit#SearchBox:focus { border-color: @accent@; }

QFrame#Sidebar { background-color: @surface@; border: none; }
QLabel#SideHeading { color: @muted@; font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 11px 12px 4px 12px; }
QPushButton#SideItem {
  background: transparent; border: 1px solid transparent; border-radius: 17px;
  text-align: left; padding: 0px; min-height: 35px; max-height: 35px;
}
QPushButton#SideItem:hover { background-color: @glass_hover@; }
QPushButton#SideItem:checked { background: @side_active_bg@; border-color: @side_active_border@; }
QLabel#SideText { color: @text@; font-size: 12.5px; font-weight: 500; background: transparent; }
QLabel#SideText[active="true"] { color: @side_active_text@; font-weight: 700; }
QLabel#SideCount { color: @muted@; font-size: 12px; font-weight: 600; background: transparent; padding: 0px 4px; }
QLabel#SideCount[active="true"] { color: @side_active_text@; font-weight: 700; }

QFrame#ListHeader { background-color: @header_bg@; border: 1px solid @hairline@; border-radius: 10px; }
QLabel#ColHeader { color: @muted@; font-size: 11px; font-weight: 700; background: transparent; }

QFrame#TaskCard { background-color: @elevated@; border: 1px solid @hairline@; border-radius: 12px; }
QFrame#TaskCard:hover { background-color: @card_hover@; border-color: @border_solid@; }
QFrame#TaskCard[selected="true"] { background-color: @row_selected@; border: 1.5px solid @row_selected_border@; }
QWidget#RowActions { background: transparent; }
QPushButton#RowBtn { background-color: @tool_bg@; border: 1px solid @tool_border@; border-radius: 8px; padding: 4px; }
QPushButton#RowBtn:hover { background-color: @tool_hover_bg@; border-color: @tool_hover_border@; }

QFrame#StatusBar { background-color: @surface@; border: none; border-top: 1px solid @hairline@; }
QLabel#StatusItem { color: @status_fg@; font-size: 12px; font-weight: 500; background: transparent; }
QLabel#StatusSpeed { color: @status_fg@; font-size: 12px; font-weight: 600; background: transparent; }
QLabel#StatusSpeed[active="true"] { color: @accent@; }

QFrame#SegTabBar { background-color: @seg_bar_bg@; border: 1px solid @hairline@; border-radius: 12px; padding: 3px; }
QPushButton#SegTabBtn {
  background: transparent; color: @muted@; border: 1px solid transparent;
  border-radius: 9px; padding: 6px 14px; font-size: 12px; font-weight: 600;
}
QPushButton#SegTabBtn:checked { background-color: @elevated@; color: @title@; border-color: @border_solid@; }

QFrame#SettingsSidebar { background-color: @surface@; border: none; }
QPushButton#SettingsNavItem {
  background: transparent; color: @text@; border: 1px solid transparent;
  border-radius: 11px; padding: 8px 12px; text-align: left; font-size: 12.5px; font-weight: 500;
}
QPushButton#SettingsNavItem:hover { background-color: @glass_hover@; }
QPushButton#SettingsNavItem:checked {
  background: @side_active_bg@; border-color: @side_active_border@;
  color: @side_active_text@; font-weight: 700;
}
QPushButton#ThemeCard { background-color: @elevated@; border: 1.5px solid @hairline@; border-radius: 13px; padding: 0px; }
QPushButton#ThemeCard:hover { border-color: @border_solid@; }
QPushButton#ThemeCard[selected="true"] { border: 2px solid @accent@; background-color: @accent_soft@; }
QLabel#ThemeModeBadge[mode_kind="light"] {
  background-color: rgba(217,119,6,0.13); color: @badge_light_fg@;
  border: 1px solid rgba(217,119,6,0.34); border-radius: 8px; padding: 1px 7px; font-size: 10px; font-weight: 600;
}
QLabel#ThemeModeBadge[mode_kind="dark"] {
  background-color: rgba(99,102,241,0.14); color: @badge_dark_fg@;
  border: 1px solid rgba(99,102,241,0.34); border-radius: 8px; padding: 1px 7px; font-size: 10px; font-weight: 600;
}

QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
  background-color: @input@; color: @text@; border: 1px solid @border_solid@;
  border-radius: 10px; padding: 5px 10px; selection-background-color: @accent@; selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: @accent@; }

QPushButton {
  background-color: @elevated@; color: @text@; border: 1px solid @border_solid@;
  border-radius: 10px; padding: 7px 14px; font-weight: 500;
}
QPushButton:hover { background-color: @hover_surface@; border-color: @accent@; }
QPushButton[class="primary"] {
  background: @accent_grad@; color: #ffffff; border: 1px solid rgba(255,255,255,0.16);
  font-weight: 600; padding: 8px 18px;
}
QPushButton[class="primary"]:hover { background: @accent_grad_hover@; }
QPushButton[class="neutral"] { background-color: @glass_card@; border: 1px solid @border_solid@; color: @text@; }
QPushButton[class="neutral"]:hover { background-color: @danger_soft@; border-color: @danger@; color: @danger@; }
QPushButton[class="subtle"] { background-color: @glass@; border: 1px solid @glass_border@; color: @text@; padding: 6px 12px; }
QPushButton[class="subtle"]:hover { background-color: @glass_hover@; border-color: @border_solid@; }

QPushButton#AddBtn {
  background: @accent_grad@; color: #ffffff; border: 1px solid rgba(255,255,255,0.20);
  border-radius: 20px; padding: 0px 20px; min-height: 40px; max-height: 40px; font-size: 13.5px; font-weight: 700;
}
QPushButton#AddBtn:hover { background: @accent_grad_hover@; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 3px; }
QScrollBar::handle:vertical { background: @scrollbar@; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @accent@; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background-color: @elevated@; color: @text@; border: 1px solid @border_solid@; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 7px; }
QMenu::item:selected { background-color: @accent@; color: #ffffff; }
QMenu::separator { height: 1px; background: @hairline@; margin: 5px 8px; }

QDialog#InfoDialog { background-color: @bg@; }
QDialog#InfoDialog QFrame#Card { background-color: @elevated@; border: 1px solid @hairline@; border-radius: 13px; }
QScrollArea { border: none; background: transparent; }
QWidget#ScrollContent { background: transparent; }
QWidget#Page { background: @bg_grad@; }
"""


def build_qss(tokens: dict) -> str:
    qss = QSS_TEMPLATE
    for k, v in tokens.items():
        if isinstance(v, str):
            qss = qss.replace("@" + k + "@", v)
    return qss


def build_palette(tokens: dict) -> QtGui.QPalette:
    p = QtGui.QPalette()
    c = QtGui.QColor
    p.setColor(QtGui.QPalette.Window, c(tokens["bg"]))
    p.setColor(QtGui.QPalette.WindowText, c(tokens["text"]))
    p.setColor(QtGui.QPalette.Base, c(tokens["input"]))
    p.setColor(QtGui.QPalette.AlternateBase, c(tokens["surface_solid"]))
    p.setColor(QtGui.QPalette.Text, c(tokens["text"]))
    p.setColor(QtGui.QPalette.Button, c(tokens["elevated"]))
    p.setColor(QtGui.QPalette.ButtonText, c(tokens["text"]))
    p.setColor(QtGui.QPalette.Highlight, c(tokens["accent"]))
    p.setColor(QtGui.QPalette.HighlightedText, c("#ffffff"))
    p.setColor(QtGui.QPalette.PlaceholderText, c(tokens["muted"]))
    return p


def apply_app_theme(theme: str, *, force: bool = False):
    global _ACTIVE_THEME_ID, _ACTIVE_TOKENS, _THEME_APPLIED_ONCE, _STYLE_INSTALLED_APP_ID, _APPLYING_THEME, _DWM_FILTER
    tid = resolve_theme_id(theme)
    if _APPLYING_THEME:
        return
    if not force and _THEME_APPLIED_ONCE and tid == _ACTIVE_THEME_ID:
        return
    _APPLYING_THEME = True
    try:
        _ACTIVE_THEME_ID = tid
        tokens = compose_tokens(tid)
        _ACTIVE_TOKENS = tokens
        app = QtWidgets.QApplication.instance()
        if app:
            app_id = id(app)
            if _STYLE_INSTALLED_APP_ID != app_id:
                if not isinstance(app.style(), ModernStyle):
                    app.setStyle(ModernStyle())
                _STYLE_INSTALLED_APP_ID = app_id
            if _DWM_FILTER is None:
                _DWM_FILTER = _DwmTitlebarFilter(app)
                app.installEventFilter(_DWM_FILTER)
            visible_wins = [
                w for w in app.topLevelWidgets()
                if _is_widget_alive(w) and w.isVisible() and _is_decorated_top_window(w)
            ]
            for w in visible_wins:
                w.setUpdatesEnabled(False)
            try:
                app.setPalette(build_palette(tokens))
                if _THEME_APPLIED_ONCE:
                    app.setStyleSheet("")
                app.setStyleSheet(build_qss(tokens))
                for w in app.topLevelWidgets():
                    if not _is_widget_alive(w):
                        continue
                    if w.isVisible():
                        apply_windows_titlebar(w, tokens)
                    if hasattr(w, "_refresh_theme_widgets") and (w.isVisible() or isinstance(w, QtWidgets.QMainWindow)):
                        try:
                            w._refresh_theme_widgets()
                        except Exception:
                            pass
            finally:
                for w in visible_wins:
                    if _is_widget_alive(w):
                        w.setUpdatesEnabled(True)
                        w.update()
            _THEME_APPLIED_ONCE = True
    finally:
        _APPLYING_THEME = False
