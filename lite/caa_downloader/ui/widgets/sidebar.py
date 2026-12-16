# -*- coding: utf-8 -*-
"""Sidebar navigation pill item."""

from typing import Optional

from PySide6 import QtCore, QtWidgets

from caa_downloader.ui.icons import line_icon, tabular_font, trailing_align
from caa_downloader.ui.theme import current_tokens


class SideItem(QtWidgets.QPushButton):
    """Sidebar entry: colored icon + label + clean borderless count; glowing blue active pill."""

    def __init__(self, key: str, icon_name: str, text: str, with_count: bool = True,
                 hide_zero: bool = False, icon_color: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.key = key
        self._icon_name = icon_name
        self._icon_color = icon_color
        self._hide_zero = hide_zero
        self._count = 0
        self.setObjectName("SideItem")
        self.setCheckable(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 12, 0)
        lay.setSpacing(10)
        self._ic = QtWidgets.QLabel()
        self._ic.setFixedSize(18, 18)
        self._lbl = QtWidgets.QLabel(text)
        self._lbl.setObjectName("SideText")
        self._lbl.setProperty("active", False)
        lay.addWidget(self._ic, 0, QtCore.Qt.AlignVCenter)
        lay.addWidget(self._lbl, 1, QtCore.Qt.AlignVCenter)
        self.count_lbl = None
        if with_count:
            self.count_lbl = QtWidgets.QLabel("0")
            self.count_lbl.setObjectName("SideCount")
            self.count_lbl.setProperty("active", False)
            self.count_lbl.setAlignment(trailing_align())
            tabular_font(self.count_lbl)
            lay.addWidget(self.count_lbl, 0, QtCore.Qt.AlignVCenter)
            if hide_zero:
                self.count_lbl.setVisible(False)
        for w in (self._ic, self._lbl, self.count_lbl):
            if w is not None:
                w.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.toggled.connect(self._sync_visual)
        self._sync_visual(False)

    def _sync_visual(self, checked: bool = False):
        checked = self.isChecked()
        t = current_tokens()
        ic_col = self._icon_color or (t["icon_active"] if checked else t["icon_fg"])
        self._ic.setPixmap(line_icon(self._icon_name, ic_col, 18).pixmap(18, 18))
        for w in (self._lbl, self.count_lbl):
            if w is not None:
                w.setProperty("active", checked)
                w.style().unpolish(w)
                w.style().polish(w)

    def refresh_theme(self):
        self._sync_visual(self.isChecked())

    def set_count(self, n: int):
        self._count = n
        if self.count_lbl is not None:
            self.count_lbl.setText(str(n))
            if self._hide_zero:
                self.count_lbl.setVisible(n > 0)
