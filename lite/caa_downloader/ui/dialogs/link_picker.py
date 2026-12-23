# -*- coding: utf-8 -*-
"""Choose which links of a page or list to download: search, file type and, if asked for, size."""

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional
from urllib.parse import unquote, urlsplit

from PySide6 import QtCore, QtWidgets

from caa_downloader.utils import format_bytes

_PAGES = {"", ".html", ".htm", ".php", ".asp", ".aspx", ".jsp", ".xhtml"}


def link_name(url: str, filename: str = "") -> str:
    return (filename or unquote(os.path.basename(urlsplit(url).path.rstrip("/"))) or urlsplit(url).netloc or url).strip()


def link_ext(url: str, filename: str = "") -> str:
    """'.zip', or "" for a normal web page."""
    path = filename or unquote(urlsplit(url).path)
    ext = os.path.splitext(path)[1].lower()
    return "" if ext in _PAGES or len(ext) > 10 or not ext[1:].isalnum() else ext


class _SizeItem(QtWidgets.QTableWidgetItem):
    def __lt__(self, other):
        return (self.data(QtCore.Qt.UserRole) or 0) < (other.data(QtCore.Qt.UserRole) or 0)


class LinkPickerDialog(QtWidgets.QDialog):
    """
    `items` are dicts with url, filename and anything else the caller needs back.
    `size_of(item) -> bytes` runs in threads; without it there is no size column and filter.
    """

    _sig_size = QtCore.Signal(int, "qlonglong")

    def __init__(self, items: List[dict], tr, parent=None, *, size_of: Optional[Callable[[dict], int]] = None):
        super().__init__(parent)
        self.tr, self._size_of = tr, size_of
        self.items = []
        seen = set()
        for it in items:
            url = str(it.get("url") or "").strip()
            if url and url not in seen:
                seen.add(url)
                self.items.append(it)
        self.sizes = {}
        self._stop = threading.Event()
        self.setObjectName("InfoDialog")
        self.setWindowTitle(tr.tr("Choose Links"))
        self.resize(820, 540)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)

        row = QtWidgets.QHBoxLayout()
        self.le_search = QtWidgets.QLineEdit()
        self.le_search.setPlaceholderText(tr.tr("Search in names and addresses"))
        self.le_search.setClearButtonEnabled(True)
        self.cb_type = QtWidgets.QComboBox()
        self.cb_type.addItem(tr.tr("All links"), None)
        exts = sorted({link_ext(i["url"], i.get("filename") or "") for i in self.items} - {""})
        if exts:
            self.cb_type.addItem(tr.tr("Files only"), "*")
            for e in exts:
                self.cb_type.addItem(e, e)
        row.addWidget(self.le_search, 1)
        row.addWidget(self.cb_type)
        self.sp_min = self.sp_max = self.btn_sizes = None
        if size_of is not None:
            self.sp_min, self.sp_max = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
            for sp, text in ((self.sp_min, tr.tr("Min. size")), (self.sp_max, tr.tr("Max. size"))):
                sp.setRange(0, 10_000_000)
                sp.setSuffix(" MB")
                sp.setSpecialValueText(text)
                sp.setToolTip(text)
                sp.setEnabled(False)
                sp.valueChanged.connect(self._filter)
                row.addWidget(sp)
            self.btn_sizes = QtWidgets.QPushButton(tr.tr("Get Sizes"))
            self.btn_sizes.setProperty("class", "subtle")
            self.btn_sizes.clicked.connect(self.load_sizes)
            row.addWidget(self.btn_sizes)
        v.addLayout(row)

        headers = [tr.tr("File"), tr.tr("Type"), tr.tr("URL")]
        if size_of is not None:
            headers.insert(2, tr.tr("Size"))
        self.table = QtWidgets.QTableWidget(len(self.items), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for r, it in enumerate(self.items):
            ext = link_ext(it["url"], it.get("filename") or "")
            c0 = QtWidgets.QTableWidgetItem(link_name(it["url"], it.get("filename") or ""))
            c0.setFlags(c0.flags() | QtCore.Qt.ItemIsUserCheckable)
            c0.setCheckState(QtCore.Qt.Checked if ext or not exts else QtCore.Qt.Unchecked)
            c0.setData(QtCore.Qt.UserRole, r)
            self.table.setItem(r, 0, c0)
            self.table.setItem(r, 1, QtWidgets.QTableWidgetItem(ext))
            self.table.setItem(r, len(headers) - 1, QtWidgets.QTableWidgetItem(it["url"]))
            if size_of is not None:
                self.table.setItem(r, 2, _SizeItem(""))
        self.table.setColumnWidth(0, 300)
        self.table.setSortingEnabled(True)
        v.addWidget(self.table, 1)

        row = QtWidgets.QHBoxLayout()
        self.lbl = QtWidgets.QLabel()
        self.lbl.setObjectName("MetaLabel")
        for text, state in ((tr.tr("Select All"), True), (tr.tr("Select None"), False)):
            b = QtWidgets.QPushButton(text)
            b.setProperty("class", "subtle")
            b.clicked.connect(lambda _=False, on=state: self.check_visible(on))
            row.addWidget(b)
        row.addWidget(self.lbl, 1)
        cancel = QtWidgets.QPushButton(tr.tr("Cancel"))
        cancel.setProperty("class", "subtle")
        cancel.clicked.connect(self.reject)
        self.btn_ok = QtWidgets.QPushButton(tr.tr("Continue"))
        self.btn_ok.setProperty("class", "primary")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(self.btn_ok)
        v.addLayout(row)

        self.le_search.textChanged.connect(self._filter)
        self.cb_type.currentIndexChanged.connect(self._filter)
        self.table.itemChanged.connect(lambda i: i.column() == 0 and self._count())
        self._sig_size.connect(self._show_size)
        self._count()

    def _rows(self):
        """(table row, item index) in the current order."""
        for r in range(self.table.rowCount()):
            yield r, self.table.item(r, 0).data(QtCore.Qt.UserRole)

    def _filter(self):
        words = self.le_search.text().lower().split()
        kind = self.cb_type.currentData()
        low = self.sp_min.value() * 1024 * 1024 if self.sp_min else 0
        high = self.sp_max.value() * 1024 * 1024 if self.sp_max else 0
        for r, i in self._rows():
            it = self.items[i]
            text = f"{link_name(it['url'], it.get('filename') or '')} {it['url']}".lower()
            ext = self.table.item(r, 1).text()
            size = self.sizes.get(i, 0)
            show = all(w in text for w in words) and (kind is None or (bool(ext) if kind == "*" else ext == kind))
            # files of unknown size stay visible, so nothing disappears without a reason
            if size > 0 and ((low and size < low) or (high and size > high)):
                show = False
            self.table.setRowHidden(r, not show)
        self._count()

    def check_visible(self, on: bool):
        self.table.blockSignals(True)
        for r, _i in self._rows():
            if not self.table.isRowHidden(r):
                self.table.item(r, 0).setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
        self.table.blockSignals(False)
        self.table.viewport().update()
        self._count()

    def _count(self):
        chosen = self.selected_items()
        text = f"{len(chosen)} / {len(self.items)}"
        size = sum(self.sizes.get(i, 0) for r, i in self._rows() if self._is_chosen(r))
        self.lbl.setText(f"{text}  ·  {format_bytes(size)}" if size else text)
        self.btn_ok.setEnabled(bool(chosen))

    def _is_chosen(self, r: int) -> bool:
        return not self.table.isRowHidden(r) and self.table.item(r, 0).checkState() == QtCore.Qt.Checked

    def selected_items(self) -> List[dict]:
        """Checked links that the filter shows, in their original order."""
        return [self.items[i] for i in sorted(i for r, i in self._rows() if self._is_chosen(r))]

    # ---------- Sizes ----------

    def load_sizes(self):
        """Asks the servers only when the user wants it: one small request per visible link."""
        self.btn_sizes.setEnabled(False)
        wanted = [i for r, i in self._rows() if not self.table.isRowHidden(r) and i not in self.sizes]

        def one(i):
            if self._stop.is_set():
                return
            try:
                size = int(self._size_of(self.items[i]) or 0)
            except Exception:
                size = 0
            try:
                if not self._stop.is_set():
                    self._sig_size.emit(i, size)
            except RuntimeError:
                pass  # closed meanwhile

        def run():
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(one, wanted))
            try:
                if not self._stop.is_set():
                    self._sig_size.emit(-1, 0)
            except RuntimeError:
                pass

        threading.Thread(target=run, daemon=True, name="CAA-LinkSizes").start()

    def _show_size(self, index: int, size: int):
        if index < 0:
            self.btn_sizes.setEnabled(True)
            self.sp_min.setEnabled(True)
            self.sp_max.setEnabled(True)
            self._filter()
            return
        self.sizes[index] = size
        self.table.setSortingEnabled(False)
        for r, i in self._rows():
            if i == index:
                cell = self.table.item(r, 2)
                cell.setData(QtCore.Qt.UserRole, size)
                cell.setText(format_bytes(size) if size > 0 else self.tr.tr("Unknown size"))
                break
        self.table.setSortingEnabled(True)

    def done(self, result: int):
        self._stop.set()
        super().done(result)
