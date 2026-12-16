# -*- coding: utf-8 -*-
"""Modern pill ToggleSwitch widget (drop-in replacement for QCheckBox in Settings & Dialogs)."""

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.ui.theme import current_tokens, is_dark_theme


class ToggleSwitch(QtWidgets.QCheckBox):
    """
    Crisp vector pill Toggle Switch inheriting QCheckBox so existing
    isChecked() / setChecked() / toggled signals and layouts work seamlessly.
    """

    _TRACK_W = 40
    _TRACK_H = 22

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setMinimumHeight(26)

    def sizeHint(self) -> QtCore.QSize:
        fm = self.fontMetrics()
        txt_w = fm.horizontalAdvance(self.text()) if self.text() else 0
        gap = 10 if txt_w else 0
        return QtCore.QSize(self._TRACK_W + gap + txt_w + 4, max(26, fm.height() + 6))

    def hitButton(self, pos: QtCore.QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        t = current_tokens()
        dark = is_dark_theme()
        checked = self.isChecked()
        enabled = self.isEnabled()
        rtl = self.layoutDirection() == QtCore.Qt.RightToLeft

        h = self.height()
        tw, th = float(self._TRACK_W), float(self._TRACK_H)
        ty = (h - th) / 2.0
        tx = (self.width() - tw - 1.0) if rtl else 1.0
        track_rect = QtCore.QRectF(tx, ty, tw, th)

        # Track fill & subtle border
        if checked:
            track_col = QtGui.QColor(t["accent"] if enabled else t["border_solid"])
            border_col = track_col
        else:
            track_col = QtGui.QColor(
                "rgba(255,255,255,0.14)" if dark else "#CBD5E1"
            )
            if dark:
                track_col = QtGui.QColor(255, 255, 255, 36 if enabled else 18)
                border_col = QtGui.QColor(255, 255, 255, 44 if enabled else 20)
            else:
                track_col = QtGui.QColor("#CBD5E1" if enabled else "#E2E8F0")
                border_col = QtGui.QColor("#94A3B8" if enabled else "#CBD5E1")

        p.setBrush(track_col)
        p.setPen(QtGui.QPen(border_col, 1.0))
        p.drawRoundedRect(track_rect, th / 2.0, th / 2.0)

        # Circular thumb with soft drop shadow
        pad = 3.0
        knob_d = th - 2.0 * pad
        if rtl:
            kx = (tx + pad) if checked else (tx + tw - pad - knob_d)
        else:
            kx = (tx + tw - pad - knob_d) if checked else (tx + pad)
        ky = ty + pad

        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(0, 0, 0, 42 if dark else 34))
        p.drawEllipse(QtCore.QRectF(kx, ky + 1.0, knob_d, knob_d))
        p.setBrush(QtGui.QColor("#FFFFFF" if enabled else t["muted"]))
        p.drawEllipse(QtCore.QRectF(kx, ky, knob_d, knob_d))

        # Label text
        txt = self.text()
        if txt:
            p.setPen(QtGui.QColor(t["text"] if enabled else t["muted"]))
            p.setFont(self.font())
            if rtl:
                tr = QtCore.QRectF(0, 0, tx - 10.0, h)
                p.drawText(tr, QtCore.Qt.AlignRight | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter, txt)
            else:
                tr = QtCore.QRectF(tx + tw + 10.0, 0, max(0.0, self.width() - (tx + tw + 10.0)), h)
                p.drawText(tr, QtCore.Qt.AlignLeft | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter, txt)
