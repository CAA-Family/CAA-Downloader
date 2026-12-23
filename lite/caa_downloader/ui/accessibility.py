# -*- coding: utf-8 -*-
"""Names for screen readers, a visible keyboard focus and readable colours."""

import re
from typing import Dict, Iterable, Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets

RGB = Tuple[float, float, float]

_high_contrast = False


def set_high_contrast(on: bool) -> None:
    global _high_contrast
    _high_contrast = bool(on)


def high_contrast() -> bool:
    return _high_contrast


# ---------- Colours ----------

def _parse(spec: str) -> Optional[Tuple[RGB, float]]:
    s = str(spec or "").strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", s)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4)), 1.0
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)", s)
    if m:
        return tuple(int(m.group(i)) / 255 for i in (1, 2, 3)), float(m.group(4) or 1)
    return None


def _solid(spec: str, under: RGB) -> Optional[RGB]:
    p = _parse(spec)
    return tuple(p[1] * c + (1 - p[1]) * u for c, u in zip(p[0], under)) if p else None


def _luminance(c: RGB) -> float:
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: RGB, b: RGB) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def contrast_of(tokens: Dict[str, str], fg: str, bg: str) -> float:
    base = _solid(tokens["bg"], (1, 1, 1)) or (1, 1, 1)
    under = _solid(tokens[bg], base) or base
    return contrast(_solid(tokens[fg], under) or under, under)


def readable(color: RGB, backgrounds: Iterable[RGB], ratio: float, dark: bool) -> RGB:
    """`color`, mixed with as little white (dark theme) or black (light theme) as needed."""
    backgrounds, target = list(backgrounds), (1.0,) * 3 if dark else (0.0,) * 3
    for step in range(0, 101, 2):
        c = tuple(x + (t - x) * step / 100 for x, t in zip(color, target))
        # rounded as it will be written
        c = tuple(round(x * 255) / 255 for x in c)
        if all(contrast(c, b) >= ratio for b in backgrounds):
            return c
    return target


def _hex(c: RGB) -> str:
    return "#" + "".join(f"{round(x * 255):02X}" for x in c)


def improve_contrast(tokens: Dict[str, str]) -> Dict[str, str]:
    """
    Text gets a contrast of at least 4.5 and status colours 3.0 (WCAG AA) on all surfaces of the theme;
    colours that already pass are not touched. The "high contrast" setting asks for 7.0 and 4.5 and also covers buttons.
    """
    dark = tokens.get("mode") == "dark"
    base = _solid(tokens["bg"], (1, 1, 1))
    if base is None:
        return tokens
    surfaces = [c for c in (_solid(tokens.get(k, ""), base) for k in ("bg", "surface_solid", "elevated")) if c]
    text, status = (7.0, 4.5) if _high_contrast else (4.5, 3.0)
    for key, ratio in (("title", text), ("text", text), ("muted", text), ("status_fg", text),
                       ("success", status), ("warning", status), ("danger", status)):
        c = _solid(tokens.get(key, ""), base)
        if c and any(contrast(c, b) < ratio for b in surfaces):
            tokens[key] = _hex(readable(c, surfaces, ratio, dark))
    if _high_contrast:
        accent = _solid(tokens.get("accent", ""), base)
        if accent:
            # one plain colour instead of a gradient: no text colour is readable on every part of some gradients
            fill = _hex(readable(accent, [(1.0, 1.0, 1.0)], 4.5, dark=False))
            for key in ("accent_grad", "accent_grad_hover", "accent_pressed", "add_btn_bg", "add_btn_bg_hover", "add_btn_bg_pressed"):
                tokens[key] = fill
            tokens["primary_btn_fg"] = tokens["add_btn_fg"] = "#FFFFFF"
    return tokens


# ---------- Names and keyboard ----------

_LABELLED = (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox,
             QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit, QtWidgets.QAbstractItemView, QtWidgets.QProgressBar)


def _own_text(w) -> str:
    if not isinstance(w, QtWidgets.QAbstractButton):
        return ""
    text = w.text()
    # a symbol such as "▾" or "✕" says nothing
    return text if any(ch.isalnum() for ch in text) else ""


def name_widgets(root: QtWidgets.QWidget) -> int:
    """Give controls without readable text a name for screen readers: tooltip, placeholder or their form label."""
    labels = {}
    for form in root.findChildren(QtWidgets.QFormLayout):
        for row in range(form.rowCount()):
            label, item = form.itemAt(row, QtWidgets.QFormLayout.LabelRole), form.itemAt(row, QtWidgets.QFormLayout.FieldRole)
            if label is None or item is None or not isinstance(label.widget(), QtWidgets.QLabel):
                continue
            text = label.widget().text().strip().rstrip(":")
            fields = [item.widget()] if item.widget() else []
            if item.layout() is not None:
                fields = [item.layout().itemAt(i).widget() for i in range(item.layout().count())]
            elif fields and not isinstance(fields[0], _LABELLED):
                fields = fields[0].findChildren(QtWidgets.QWidget)
            for f in fields:
                if isinstance(f, _LABELLED) and not isinstance(f, QtWidgets.QAbstractButton):
                    labels.setdefault(f, text)
    named = 0
    for w in root.findChildren(QtWidgets.QWidget):
        if not isinstance(w, _LABELLED) or w.objectName().startswith("qt_"):
            continue
        if w.property("caa_auto_name") is None and w.accessibleName():
            continue  # set by the program on purpose
        placeholder = w.placeholderText() if hasattr(w, "placeholderText") else ""
        if _own_text(w):
            continue  # Qt reads the text itself
        name = labels.get(w) or w.toolTip() or placeholder
        if not name and isinstance(w, QtWidgets.QAbstractButton):  # cards and menu entries drawn with labels
            name = " ".join(x.text() for x in w.findChildren(QtWidgets.QLabel) if any(ch.isalnum() for ch in x.text()))
        name = re.sub(r"<[^>]+>", " ", name).strip()
        if name and name != w.accessibleName():
            w.setProperty("caa_auto_name", True)
            w.setAccessibleName(name)
            named += 1
    return named


class _FocusRing(QtWidgets.QFocusFrame):
    """Shows which button has the keyboard focus; style sheets hide the normal mark."""

    def paintEvent(self, _e):
        w = self.widget()
        if w is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1)
        color = self.palette().color(QtGui.QPalette.Highlight)
        p.setPen(QtGui.QPen(color, 2))
        p.drawRoundedRect(r, 6, 6)


class AccessibilityHelper(QtCore.QObject):
    """Names the controls of each window when it is activated; lets the Tab key reach buttons that only the mouse could use."""

    def __init__(self, app: QtWidgets.QApplication):
        super().__init__(app)
        self._ring: Optional[_FocusRing] = None
        app.focusWindowChanged.connect(self._on_window)
        app.focusChanged.connect(self._on_focus)

    def _on_focus(self, _old, new):
        by_key = QtWidgets.QApplication.mouseButtons() == QtCore.Qt.NoButton
        target = new if by_key and isinstance(new, QtWidgets.QAbstractButton) else None
        try:
            if self._ring is not None:
                self._ring.setWidget(None)
                self._ring.hide()
        except RuntimeError:
            self._ring = None  # deleted together with the window it was shown in
        if target is not None:
            if self._ring is None:
                self._ring = _FocusRing()
            self._ring.setWidget(target)

    def _on_window(self, _window: Optional[QtGui.QWindow]):
        w = QtWidgets.QApplication.activeWindow()
        if w is not None:
            QtCore.QTimer.singleShot(0, w, lambda w=w: self.prepare(w))

    @staticmethod
    def _wants_tab(b: QtWidgets.QAbstractButton) -> bool:
        if b.focusPolicy() != QtCore.Qt.NoFocus or b.objectName().startswith("qt_"):
            return False
        p = b.parentWidget()
        if isinstance(p, (QtWidgets.QTabBar, QtWidgets.QAbstractSpinBox, QtWidgets.QLineEdit)):
            return False
        while p is not None:
            if hasattr(p, "task"):
                return False  # a row of the list: hundreds of extra stops; its menu and shortcuts do the same
            p = p.parentWidget()
        return True

    @classmethod
    def prepare(cls, window: QtWidgets.QWidget):
        for b in window.findChildren(QtWidgets.QAbstractButton):
            if cls._wants_tab(b):
                b.setFocusPolicy(QtCore.Qt.TabFocus)  # a mouse click still leaves the focus where it was
        name_widgets(window)


def install(app: QtWidgets.QApplication) -> None:
    if getattr(app, "_caa_accessibility", None) is None:
        app._caa_accessibility = AccessibilityHelper(app)
