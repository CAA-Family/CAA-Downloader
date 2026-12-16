# -*- coding: utf-8 -*-
"""Language selector & About dialog for CAA Downloader Lite."""

from PySide6 import QtCore, QtGui, QtWidgets

from caa_downloader.constants import (
    APP_FULL_URL,
    APP_GITHUB_URL,
    APP_LINKS_URL,
    APP_NAME,
    APP_PORTFOLIO_URL,
    APP_SUPPORT_URL,
    APP_TELEGRAM_URL,
    APP_VERSION,
)
from caa_downloader.i18n import SUPPORTED_LANGS, Translations
from caa_downloader.ui.theme import apply_card_shadow


class LanguageDialog(QtWidgets.QDialog):
    def __init__(self, tr: Translations, parent=None):
        super().__init__(parent)
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Select Language"))
        self.setMinimumWidth(360)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)
        v.addWidget(QtWidgets.QLabel(tr.tr("Choose your preferred language:")))
        self.cb = QtWidgets.QComboBox()
        for code, name in SUPPORTED_LANGS:
            self.cb.addItem(name, code)
        v.addWidget(self.cb)
        btns = QtWidgets.QHBoxLayout()
        btns.addStretch()
        bok = QtWidgets.QPushButton(tr.tr("OK"))
        bok.setProperty("class", "primary")
        bok.clicked.connect(self.accept)
        btns.addWidget(bok)
        v.addLayout(btns)

    def get_lang(self) -> str:
        return self.cb.currentData() or "en"


class AboutDialog(QtWidgets.QDialog):
    def __init__(self, tr: Translations, parent=None):
        super().__init__(parent)
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("About"))
        self.setMinimumWidth(460)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)

        card = QtWidgets.QFrame()
        card.setObjectName("Card")
        apply_card_shadow(card)
        cv = QtWidgets.QVBoxLayout(card)
        cv.setContentsMargins(18, 16, 18, 16)
        cv.setSpacing(8)
        lbl_t = QtWidgets.QLabel(f"{APP_NAME}  v{APP_VERSION}")
        lbl_t.setObjectName("PageTitle")
        lbl_d = QtWidgets.QLabel(tr.tr("Open-source multi-connection download manager with browser extension support."))
        lbl_d.setObjectName("MetaLabel")
        lbl_d.setWordWrap(True)
        cv.addWidget(lbl_t)
        cv.addWidget(lbl_d)
        v.addWidget(card)

        links_card = QtWidgets.QFrame()
        links_card.setObjectName("Card")
        apply_card_shadow(links_card)
        lv = QtWidgets.QVBoxLayout(links_card)
        lv.setContentsMargins(18, 14, 18, 14)
        lv.setSpacing(8)
        self._link_buttons = {}
        row1 = QtWidgets.QHBoxLayout()
        row2 = QtWidgets.QHBoxLayout()
        for idx, (label_key, url) in enumerate((
            ("GitHub", APP_GITHUB_URL),
            ("Telegram Channel", APP_TELEGRAM_URL),
            ("Contact / Support", APP_SUPPORT_URL),
            ("All Links", APP_LINKS_URL),
            ("Portfolio", APP_PORTFOLIO_URL),
            ("Full Edition", APP_FULL_URL),
        )):
            btn = QtWidgets.QPushButton(tr.tr(label_key))
            btn.setProperty("class", "subtle")
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.setToolTip(url)
            btn.clicked.connect(lambda _=False, u=url: QtGui.QDesktopServices.openUrl(QtCore.QUrl(u)))
            self._link_buttons[label_key] = btn
            (row1 if idx < 3 else row2).addWidget(btn)
        lv.addLayout(row1)
        lv.addLayout(row2)
        v.addWidget(links_card)

        foot = QtWidgets.QHBoxLayout()
        foot.addStretch()
        bok = QtWidgets.QPushButton(tr.tr("Close"))
        bok.setProperty("class", "primary")
        bok.clicked.connect(self.accept)
        foot.addWidget(bok)
        v.addLayout(foot)
