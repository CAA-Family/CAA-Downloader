# -*- coding: utf-8 -*-
"""Vector QPainter line icons, typography/bidi helpers, ElidedLabel, and RTL-aware FlowLayout."""

from collections import OrderedDict
import math
from typing import Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.ui.theme import current_tokens


def set_stylesheet_cached(widget: QtWidgets.QWidget, qss: str) -> None:
    """Apply `qss` only when it differs from the widget's last cached stylesheet to avoid Qt repolish churn."""
    if widget is None:
        return
    prev = getattr(widget, "_caa_cached_qss", None)
    if prev != qss:
        widget._caa_cached_qss = qss
        widget.setStyleSheet(qss)


class LRUIconCache(OrderedDict):
    """Bounded LRU dict for QIcon caching across repeated theme/accent/skin switches."""

    def __init__(self, maxsize: int = 512):
        super().__init__()
        self.maxsize = max(32, int(maxsize or 512))

    def get(self, key, default=None):
        if key in self:
            self.move_to_end(key)
            return super().__getitem__(key)
        return default

    def __getitem__(self, key):
        val = super().__getitem__(key)
        self.move_to_end(key)
        return val

    def __setitem__(self, key, value):
        if key in self:
            self.move_to_end(key)
        super().__setitem__(key, value)
        while len(self) > self.maxsize:
            self.popitem(last=False)


def tabular_font(widget: QtWidgets.QWidget, point_size: Optional[float] = None, bold: bool = False):
    """Fixed-width digits so changing numbers never jitter (OpenType 'tnum' feature)."""
    f = widget.font()
    if point_size:
        f.setPointSizeF(point_size)
    f.setBold(bold)
    try:
        if hasattr(QtGui.QFont, "Tag"):
            f.setFeature(QtGui.QFont.Tag("tnum"), 1)
        else:
            f.setFeature("tnum", 1)
    except Exception:
        pass
    widget.setFont(f)


def trailing_align(widget: Optional[QtWidgets.QWidget] = None) -> QtCore.Qt.AlignmentFlag:
    """Visual trailing alignment immune to mixed Latin/Persian bidi flipping."""
    app = QtWidgets.QApplication.instance()
    rtl = (widget.layoutDirection() == QtCore.Qt.RightToLeft) if widget is not None else (
        bool(app) and app.layoutDirection() == QtCore.Qt.RightToLeft)
    horiz = QtCore.Qt.AlignLeft if rtl else QtCore.Qt.AlignRight
    return horiz | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter


def leading_align(widget: Optional[QtWidgets.QWidget] = None) -> QtCore.Qt.AlignmentFlag:
    """Visual leading alignment so English filenames stay anchored beside the icon in RTL."""
    app = QtWidgets.QApplication.instance()
    rtl = (widget.layoutDirection() == QtCore.Qt.RightToLeft) if widget is not None else (
        bool(app) and app.layoutDirection() == QtCore.Qt.RightToLeft)
    horiz = QtCore.Qt.AlignRight if rtl else QtCore.Qt.AlignLeft
    return horiz | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter


def ltr_iso(text: str) -> str:
    """Wrap Latin/numeric tokens with Unicode LTR isolate so RTL bidi never shuffles them."""
    return f"\u2066{text}\u2069" if text else ""


def bidi_isolate(text: str) -> str:
    """Wrap mixed-script text (e.g. Persian + Latin filenames) in Unicode FSI...PDI isolate."""
    return f"\u2068{text}\u2069" if text else ""


class ElidedLabel(QtWidgets.QLabel):
    """Single-line QLabel that smoothly elides overflowing text with '…'."""

    def __init__(self, text: str = "", mode: QtCore.Qt.TextElideMode = QtCore.Qt.ElideRight, parent=None):
        super().__init__(parent)
        self._full_text = text
        self._elide_mode = mode
        self.setAlignment(leading_align())
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self._apply_elide()

    def setText(self, text: str):
        self._full_text = text or ""
        self._apply_elide()

    def fullText(self) -> str:
        return self._full_text

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_elide()

    def _apply_elide(self):
        w = max(20, self.width() - 2)
        super().setText(self.fontMetrics().elidedText(self._full_text, self._elide_mode, w))


_ICON_CACHE: LRUIconCache = LRUIconCache(maxsize=512)


def line_icon(name: str, color: str = "#aab4c5", size: int = 20) -> QtGui.QIcon:
    """Minimal outline icons drawn with QPainter (zero external asset dependencies)."""
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    scale = 3
    px = QtGui.QPixmap(size * scale, size * scale)
    px.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(px)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.scale(size * scale / 24.0, size * scale / 24.0)
    pen = QtGui.QPen(QtGui.QColor(color), 1.8)
    pen.setCapStyle(QtCore.Qt.RoundCap)
    pen.setJoinStyle(QtCore.Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QtCore.Qt.NoBrush)
    path = QtGui.QPainterPath()
    P = QtCore.QPointF

    def poly(*pts, close=False):
        path.moveTo(P(*pts[0]))
        for q in pts[1:]:
            path.lineTo(P(*q))
        if close:
            path.closeSubpath()

    if name == "plus":
        poly((12, 5), (12, 19)); poly((5, 12), (19, 12))
    elif name == "play":
        poly((8, 5), (19, 12), (8, 19), close=True)
    elif name == "pause":
        poly((8, 5), (8, 19)); poly((16, 5), (16, 19))
    elif name == "stop":
        path.addRoundedRect(6, 6, 12, 12, 2, 2)
    elif name == "trash":
        poly((4, 7), (20, 7)); poly((9, 7), (9, 4), (15, 4), (15, 7))
        poly((6, 7), (7, 20), (17, 20), (18, 7)); poly((10, 11), (10, 16)); poly((14, 11), (14, 16))
    elif name == "folder":
        poly((3, 7), (3, 18), (21, 18), (21, 9), (11, 9), (9, 6), (4, 6), (3, 7))
    elif name == "gear":
        path.addEllipse(P(12, 12), 3, 3)
        for i in range(8):
            a = math.radians(i * 45)
            poly((12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)),
                 (12 + 8.6 * math.cos(a), 12 + 8.6 * math.sin(a)))
        path.addEllipse(P(12, 12), 6.2, 6.2)
    elif name == "search":
        path.addEllipse(P(10.5, 10.5), 6, 6); poly((15, 15), (20, 20))
    elif name == "more":
        p.setBrush(QtGui.QColor(color))
        for x in (6, 12, 18):
            p.drawEllipse(P(x, 12), 1.5, 1.5)
        p.setBrush(QtCore.Qt.NoBrush)
    elif name == "all":
        path.addRoundedRect(4, 4, 7, 7, 2, 2); path.addRoundedRect(13, 4, 7, 7, 2, 2)
        path.addRoundedRect(4, 13, 7, 7, 2, 2); path.addRoundedRect(13, 13, 7, 7, 2, 2)
    elif name == "download":
        poly((12, 4), (12, 15)); poly((7, 11), (12, 16), (17, 11)); poly((5, 20), (19, 20))
    elif name == "check":
        path.addEllipse(P(12, 12), 8.5, 8.5); poly((8, 12.5), (11, 15.5), (16, 9))
    elif name == "clock":
        path.addEllipse(P(12, 12), 8.5, 8.5); poly((12, 7), (12, 12), (15.5, 14))
    elif name == "alert":
        path.addEllipse(P(12, 12), 8.5, 8.5); poly((12, 7.5), (12, 13)); poly((12, 16), (12, 16.2))
    elif name == "video":
        path.addRoundedRect(3, 6, 14, 12, 2.5, 2.5); poly((17, 11), (21, 8), (21, 16), (17, 13))
    elif name == "zip":
        path.addRoundedRect(5, 3, 14, 18, 2, 2); poly((12, 3), (12, 12)); poly((10, 8), (14, 8))
        poly((10, 12), (14, 12), (14, 16), (10, 16), close=True)
    elif name == "app":
        path.addRoundedRect(4, 4, 16, 16, 3, 3); poly((8, 9), (11, 12), (8, 15)); poly((13, 15), (16, 15))
    elif name == "doc":
        poly((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), close=True)
        poly((14, 3), (14, 8), (19, 8)); poly((9, 13), (16, 13)); poly((9, 17), (16, 17))
    elif name == "queue":
        poly((5, 7), (19, 7)); poly((5, 12), (19, 12)); poly((5, 17), (13, 17))
    elif name == "file":
        poly((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), close=True)
    elif name == "extract":
        path.addRoundedRect(3, 5, 14, 14, 2.5, 2.5); poly((17, 12), (22, 12)); poly((19.5, 9.5), (22, 12), (19.5, 14.5))
        poly((8, 9), (12, 12), (8, 15), close=True)
    elif name == "copy":
        path.addRoundedRect(8, 8, 12, 12, 2, 2); poly((16, 8), (16, 5), (5, 5), (5, 16), (8, 16))
    elif name == "link":
        poly((10, 14), (14, 10)); poly((8.5, 11.5), (6, 14), (6, 17), (9, 18), (12, 16))
        poly((15.5, 12.5), (18, 10), (18, 7), (15, 6), (12, 8))
    elif name == "refresh":
        path.arcMoveTo(5, 5, 14, 14, 40); path.arcTo(5, 5, 14, 14, 40, 280); poly((19, 4), (19, 9), (14, 9))
    elif name == "folder-open":
        poly((3, 7), (3, 18), (19, 18), (21, 11), (9, 11), (7, 18)); poly((3, 7), (9, 7), (11, 9), (19, 9), (19, 11))
    elif name == "disk":
        path.addRoundedRect(3, 5, 18, 14, 3, 3); poly((3, 14), (21, 14))
        p.setBrush(QtGui.QColor(color))
        p.drawEllipse(P(17, 16.5), 1.1, 1.1)
        p.setBrush(QtCore.Qt.NoBrush)
    elif name == "activity":
        poly((3, 12), (7, 12), (10, 5), (14, 19), (17, 12), (21, 12))
    elif name == "stop-all":
        path.addRoundedRect(4, 5, 11, 11, 2, 2)
        poly((15, 9), (19, 9), (19, 19), (9, 19), (9, 16))
    elif name == "trash-check":
        poly((3, 6), (17, 6)); poly((7, 6), (7, 4), (13, 4), (13, 6))
        poly((5, 6), (6, 19), (12, 19)); poly((15, 6), (14.5, 11))
        poly((13.5, 16.5), (16, 19), (21, 13.5))
    elif name == "queue-play":
        poly((4, 6), (15, 6)); poly((4, 11), (12, 11)); poly((4, 16), (11, 16))
        poly((15, 12), (21, 15.5), (15, 19), close=True)
    elif name == "queue-stop":
        poly((4, 6), (15, 6)); poly((4, 11), (12, 11)); poly((4, 16), (11, 16))
        path.addRoundedRect(14.5, 12.5, 6, 6, 1.2, 1.2)
    elif name == "bolt":
        poly((13, 2.5), (5.5, 13.5), (11.5, 13.5), (10.5, 21.5), (18.5, 10.5), (12.5, 10.5), close=True)
    elif name == "globe":
        path.addEllipse(P(12, 12), 8.5, 8.5)
        path.addEllipse(P(12, 12), 4.0, 8.5)
        poly((3.8, 12), (20.2, 12))
    elif name == "palette":
        path.addEllipse(P(12, 12), 8.5, 8.5)
        p.setBrush(QtGui.QColor(color))
        for cx, cy in ((8.5, 9.5), (12, 7.5), (15.5, 9.5), (9.5, 14.5)):
            p.drawEllipse(P(cx, cy), 1.2, 1.2)
        p.setBrush(QtCore.Qt.NoBrush)
    elif name == "sliders":
        poly((4, 7), (20, 7)); poly((4, 12), (20, 12)); poly((4, 17), (20, 17))
        p.setBrush(QtGui.QColor(color))
        p.drawEllipse(P(9, 7), 1.8, 1.8)
        p.drawEllipse(P(15, 12), 1.8, 1.8)
        p.drawEllipse(P(10, 17), 1.8, 1.8)
        p.setBrush(QtCore.Qt.NoBrush)
    p.drawPath(path)
    p.end()
    icon = QtGui.QIcon(px)
    _ICON_CACHE[key] = icon
    return icon


def make_tool_button(icon_name: str, tip: str, object_name: str = "ToolBtn", size: int = 19,
                     color: Optional[str] = None, btn_size: Optional[int] = None) -> QtWidgets.QPushButton:
    b = QtWidgets.QPushButton()
    b.setObjectName(object_name)
    b._icon_name = icon_name
    b._icon_size = size
    b._icon_fixed_color = color
    c = color or current_tokens()["icon_fg"]
    b.setIcon(line_icon(icon_name, c, size))
    b.setIconSize(QtCore.QSize(size, size))
    b.setToolTip(tip)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    b.setFocusPolicy(QtCore.Qt.NoFocus)
    bs = btn_size if btn_size is not None else (40 if object_name == "ToolBtn" else size + 14)
    b.setFixedSize(bs, bs)
    return b


def make_labeled_tool_button(
    icon_name: str,
    label: str,
    tip: str = "",
    size: int = 18,
    color: Optional[str] = None,
    min_w: int = 58,
) -> QtWidgets.QToolButton:
    b = QtWidgets.QToolButton()
    b.setObjectName("LabeledToolBtn")
    b._icon_name = icon_name
    b._icon_size = size
    b._icon_fixed_color = color
    c = color or current_tokens()["icon_fg"]
    b.setIcon(line_icon(icon_name, c, size))
    b.setIconSize(QtCore.QSize(size, size))
    b.setText(label)
    b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
    b.setToolTip(tip or label)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    b.setFocusPolicy(QtCore.Qt.NoFocus)
    b.setMinimumWidth(min_w)
    b.setFixedHeight(52)
    return b


def refresh_tool_button(b: QtWidgets.QAbstractButton):
    name = getattr(b, "_icon_name", None)
    if name:
        size = getattr(b, "_icon_size", 19)
        color = getattr(b, "_icon_fixed_color", None) or current_tokens()["icon_fg"]
        b.setIcon(line_icon(name, color, size))


class FlowLayout(QtWidgets.QLayout):
    """RTL-aware wrapping flow layout."""

    def __init__(self, parent=None, margin=0, spacing=6):
        super().__init__(parent)
        self.itemList: List[QtWidgets.QLayoutItem] = []
        self.setContentsMargins(margin, margin, margin, margin)
        self._hspacing = spacing
        self._vspacing = spacing

    def addItem(self, item):
        self.itemList.append(item)

    def count(self):
        return len(self.itemList)

    def itemAt(self, index):
        if 0 <= index < len(self.itemList):
            return self.itemList[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self.itemList):
            return self.itemList.pop(index)
        return None

    def expandingDirections(self):
        return QtCore.Qt.Orientations(QtCore.Qt.Orientation(0))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.doLayout(QtCore.QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.doLayout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QtCore.QSize()
        for item in self.itemList:
            size = size.expandedTo(item.minimumSize())
        m, _, _, b = self.getContentsMargins()
        size += QtCore.QSize(2 * m, b)
        return size

    def _is_rtl(self) -> bool:
        w = self.parentWidget()
        return bool(w and w.layoutDirection() == QtCore.Qt.RightToLeft)

    def doLayout(self, rect, testOnly):
        left, top, right, bottom = self.getContentsMargins()
        eff = rect.adjusted(+left, +top, -right, -bottom)
        rtl = self._is_rtl()
        x = (eff.right() + 1) if rtl else eff.x()
        y = eff.y()
        lineHeight = 0
        for item in self.itemList:
            hint = item.sizeHint()
            w, h = hint.width(), hint.height()
            spaceX = self._hspacing
            spaceY = self._vspacing
            if rtl:
                if (x - w) < eff.left() and lineHeight > 0:
                    x = eff.right() + 1
                    y = y + lineHeight + spaceY
                    lineHeight = 0
                if not testOnly:
                    item.setGeometry(QtCore.QRect(QtCore.QPoint(x - w, y), hint))
                x = x - w - spaceX
            else:
                nextX = x + w + spaceX
                if nextX - spaceX > eff.right() and lineHeight > 0:
                    x = eff.x()
                    y = y + lineHeight + spaceY
                    nextX = x + w + spaceX
                    lineHeight = 0
                if not testOnly:
                    item.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
                x = nextX
            lineHeight = max(lineHeight, h)
        return y + lineHeight - rect.y() + bottom
