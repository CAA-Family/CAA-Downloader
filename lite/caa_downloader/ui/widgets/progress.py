# -*- coding: utf-8 -*-
"""Custom painted widgets: FileTypeIcon, SlimProgress, SegmentedProgress, Sparkline."""

import math
from collections import deque

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import CATEGORY_COLOR, CATEGORY_ICON, COLOR_ACCENT
from caa_downloader.ui.icons import line_icon
from caa_downloader.ui.theme import current_tokens, is_dark_theme, status_color


class FileTypeIcon(QtWidgets.QWidget):
    """Fixed file-type glyph with a subtle category tint and corner status dot."""

    def __init__(self, parent=None, *, size: int = 44):
        super().__init__(parent)
        self._size = max(28, int(size or 44))
        self.setFixedSize(self._size, self._size)
        self._cat = "video"
        self._status = "queued"

    def set_state(self, cat: str, status: str):
        if cat != self._cat or status != self._status:
            self._cat, self._status = cat, status
            self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        t = current_tokens()
        dark = is_dark_theme()
        s = float(self._size)
        scale = s / 44.0
        cat_hex = CATEGORY_COLOR.get(self._cat, t["icon_tile_fg"])
        qc = QtGui.QColor(cat_hex)
        tile = QtCore.QRectF(2.5 * scale, 2.5 * scale, 37.0 * scale, 37.0 * scale)
        if dark:
            p.setBrush(QtGui.QColor(qc.red(), qc.green(), qc.blue(), 26))
            p.setPen(QtGui.QPen(QtGui.QColor(qc.red(), qc.green(), qc.blue(), 58), 1.0))
        else:
            p.setBrush(QtGui.QColor(qc.red(), qc.green(), qc.blue(), 22))
            p.setPen(QtGui.QPen(QtGui.QColor(qc.red(), qc.green(), qc.blue(), 50), 1.0))
        p.drawRoundedRect(tile, 11.0 * scale, 11.0 * scale)
        ic_col = cat_hex if dark else t["icon_tile_fg"]
        ic_px = max(16, int(round(20 * scale)))
        ic_off = int(round(11 * scale))
        ic = line_icon(CATEGORY_ICON.get(self._cat, "file"), ic_col, ic_px)
        ic.paint(p, QtCore.QRect(ic_off, ic_off, ic_px, ic_px))
        col = QtGui.QColor(status_color(self._status))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(t["elevated"]))
        p.drawEllipse(QtCore.QPointF(35.5 * scale, 35.5 * scale), 6.5 * scale, 6.5 * scale)
        p.setBrush(col)
        p.drawEllipse(QtCore.QPointF(35.5 * scale, 35.5 * scale), 4.3 * scale, 4.3 * scale)


_reduce_motion = False


def set_reduce_motion(on: bool) -> None:
    """Progress bars created or updated from now on do not animate."""
    global _reduce_motion
    _reduce_motion = bool(on)


class SlimProgress(QtWidgets.QWidget):
    """Flat, thin, rounded progress bar. Active bars get a soft moving shimmer inside."""

    def __init__(self, height: int = 5, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self._value = 0.0
        self._color = QtGui.QColor(COLOR_ACCENT)
        self._shimmer = False
        self._phase = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(36)
        self._timer.timeout.connect(self._advance)

    def set_value(self, v: float):
        v = max(0.0, min(100.0, float(v or 0)))
        if v != self._value:
            self._value = v
            self.update()

    def value(self) -> float:
        return self._value

    def set_color(self, color: str):
        c = QtGui.QColor(color)
        if c != self._color:
            self._color = c
            self.update()

    def set_shimmer(self, on: bool):
        on = bool(on) and not _reduce_motion
        if on == self._shimmer:
            return
        self._shimmer = on
        if on and self.isVisible():
            self._timer.start()
        elif not on:
            self._timer.stop()
        self.update()

    def showEvent(self, e):
        if self._shimmer:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _advance(self):
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect())
        rad = r.height() / 2.0
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(255, 255, 255, 18) if is_dark_theme() else QtGui.QColor(15, 23, 42, 24))
        p.drawRoundedRect(r, rad, rad)
        w = r.width() * self._value / 100.0
        if w <= 0:
            return
        w = max(w, r.height())
        fill = QtCore.QRectF(r.left(), r.top(), min(w, r.width()), r.height())
        path = QtGui.QPainterPath()
        path.addRoundedRect(fill, rad, rad)
        p.setBrush(self._color)
        p.drawPath(path)
        if self._shimmer:
            p.setClipPath(path)
            band = max(48.0, fill.width() * 0.38)
            x = fill.left() - band + (fill.width() + band) * self._phase
            g = QtGui.QLinearGradient(x, 0, x + band, 0)
            g.setColorAt(0.0, QtGui.QColor(255, 255, 255, 0))
            g.setColorAt(0.5, QtGui.QColor(255, 255, 255, 82))
            g.setColorAt(1.0, QtGui.QColor(255, 255, 255, 0))
            p.setBrush(g)
            p.drawRect(QtCore.QRectF(x, fill.top(), band, fill.height()))


class SegmentedProgress(QtWidgets.QWidget):
    """
    Live IDM-style multi-connection segment map for Download File Info.
    When real byte-range segments are supplied via set_segments(), renders each
    segment's exact filled byte span proportionally with a live active pulse.
    Falls back cleanly to a 32-block segmented progress bar for single-stream/media tasks.
    """

    def __init__(self, segments: int = 32, height: int = 12, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self._segments = segments
        self._real_segments = []
        self._total_bytes = 0
        self._value = 0.0
        self._color = QtGui.QColor(COLOR_ACCENT)
        self._active = False
        self._pulse = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)

    def set_value(self, v: float):
        v = max(0.0, min(100.0, float(v or 0)))
        if v != self._value:
            self._value = v
            self.update()

    def set_segments(self, segments_data, total_bytes: int = 0):
        """Pass list of dicts [{'start_byte', 'end_byte', 'downloaded', 'status'}, ...]."""
        self._real_segments = list(segments_data or [])
        self._total_bytes = int(total_bytes or 0)
        self.update()

    def set_color(self, color: str):
        c = QtGui.QColor(color)
        if c != self._color:
            self._color = c
            self.update()

    def set_active(self, on: bool):
        if on == self._active:
            return
        self._active = on
        if on and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def showEvent(self, e):
        if self._active:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self._pulse = (self._pulse + 0.14) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtCore.Qt.NoPen)
        empty_col = QtGui.QColor(255, 255, 255, 22) if is_dark_theme() else QtGui.QColor(15, 23, 42, 24)
        w = float(self.width())
        h = float(self.height())

        # Mode A: real live byte-range segment map
        if self._real_segments and self._total_bytes > 0:
            total = float(self._total_bytes)
            bg_rect = QtCore.QRectF(0.0, 0.0, w, h)
            p.setBrush(empty_col)
            p.drawRoundedRect(bg_rect, 4.0, 4.0)

            clip = QtGui.QPainterPath()
            clip.addRoundedRect(bg_rect, 4.0, 4.0)
            p.setClipPath(clip)

            sep_col = QtGui.QColor(current_tokens()["bg"])
            pulse_f = 0.5 + 0.5 * math.sin(self._pulse)

            for seg in self._real_segments:
                s0 = float(seg.get("start_byte", 0))
                s1 = float(seg.get("end_byte", 0))
                dl = float(seg.get("downloaded", 0))
                st = str(seg.get("status") or "")
                seg_len = max(1.0, s1 - s0 + 1.0)
                x0 = (s0 / total) * w
                seg_w = (seg_len / total) * w
                fill_w = min(seg_w, (dl / total) * w)

                if fill_w > 0.4:
                    c = QtGui.QColor(self._color)
                    if st == "done":
                        c.setAlphaF(0.95)
                    elif st == "active" and self._active:
                        c.setAlphaF(0.76 + 0.22 * pulse_f)
                    elif st == "error":
                        c = QtGui.QColor("#ff6b6b")
                        c.setAlphaF(0.85)
                    else:
                        c.setAlphaF(0.68)
                    p.setBrush(c)
                    p.drawRect(QtCore.QRectF(x0, 0.0, fill_w, h))
                    if st == "active" and self._active and fill_w < seg_w:
                        tip = QtGui.QColor("#E0F2FE" if is_dark_theme() else "#ffffff")
                        tip.setAlphaF(0.55 + 0.35 * pulse_f)
                        p.setBrush(tip)
                        p.drawRect(QtCore.QRectF(max(x0, x0 + fill_w - 2.5), 0.0, 2.5, h))

                # Crisp hairline boundary between segments
                if x0 > 1.5:
                    p.setBrush(sep_col)
                    p.drawRect(QtCore.QRectF(x0 - 0.75, 0.0, 1.5, h))
            return

        # Mode B: classic 32-block segmented progress bar fallback
        gap = 3.0
        n = self._segments
        sw = max(2.0, (w - gap * (n - 1)) / n)
        filled = self._value / 100.0 * n
        for i in range(n):
            x = i * (sw + gap)
            rect = QtCore.QRectF(x, 0, sw, h)
            p.setBrush(empty_col)
            p.drawRoundedRect(rect, 3, 3)
            frac = max(0.0, min(1.0, filled - i))
            if frac > 0:
                c = QtGui.QColor(self._color)
                alpha = 0.38 + 0.62 * frac
                if self._active and 0 < frac < 1.0:
                    alpha = min(1.0, alpha + 0.22 * (0.5 + 0.5 * math.sin(self._pulse)))
                c.setAlphaF(alpha)
                p.setBrush(c)
                p.drawRoundedRect(rect, 3, 3)


class Sparkline(QtWidgets.QWidget):
    """Live theme-accent mini speed graph with soft gradient fill."""

    def __init__(self, points: int = 60, width: int = 164, height: int = 26, parent=None):
        super().__init__(parent)
        self.setFixedSize(width, height)
        self._data = deque([0.0] * points, maxlen=points)
        self._is_flat_zero = True

    def is_idle_flat(self) -> bool:
        return self._is_flat_zero

    def push(self, v: float):
        val = float(v or 0.0)
        if val <= 0.0 and self._is_flat_zero:
            return
        self._data.append(val)
        self._is_flat_zero = (val <= 0.0 and max(self._data) <= 0.0)
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        data = list(self._data)
        peak = max(data)
        w, h = self.width() - 8, self.height() - 8
        n = len(data)
        base_y = self.height() - 3.5
        stroke = QtGui.QColor(current_tokens().get("spark", "#0D9488"))
        if peak <= 0.0:
            g_idle = QtGui.QLinearGradient(0, base_y - 8, 0, base_y)
            g_idle.setColorAt(0, QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 0))
            g_idle.setColorAt(1, QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 42))
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(g_idle)
            p.drawRect(QtCore.QRectF(3, base_y - 8, self.width() - 6, 8))
            pen = QtGui.QPen(QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 145), 1.6)
            pen.setCapStyle(QtCore.Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QtCore.QPointF(3, base_y), QtCore.QPointF(self.width() - 4, base_y))
            return
        pts = [QtCore.QPointF(3 + i * w / (n - 1), 4 + h - (v / peak) * h) for i, v in enumerate(data)]
        area = QtGui.QPainterPath()
        area.moveTo(pts[0].x(), base_y)
        for q in pts:
            area.lineTo(q)
        area.lineTo(pts[-1].x(), base_y)
        area.closeSubpath()
        g = QtGui.QLinearGradient(0, 2, 0, self.height())
        g.setColorAt(0.0, QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 110))
        g.setColorAt(0.75, QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 24))
        g.setColorAt(1.0, QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 0))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(g)
        p.drawPath(area)
        line = QtGui.QPainterPath()
        line.moveTo(pts[0])
        for q in pts[1:]:
            line.lineTo(q)
        pen = QtGui.QPen(stroke, 2.0)
        pen.setCapStyle(QtCore.Qt.RoundCap)
        pen.setJoinStyle(QtCore.Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(QtCore.Qt.NoBrush)
        p.drawPath(line)
        if data[-1] > 0:
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(QtGui.QColor(stroke.red(), stroke.green(), stroke.blue(), 95))
            p.drawEllipse(pts[-1], 4.4, 4.4)
            p.setBrush(QtGui.QColor("#FFFFFF") if is_dark_theme() else stroke)
            p.drawEllipse(pts[-1], 2.1, 2.1)
