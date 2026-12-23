# -*- coding: utf-8 -*-
"""Filter button inside a search box; it only writes the same filters a user can type."""

from typing import Callable, Iterable

from PySide6 import QtGui, QtWidgets

from caa_downloader.core.task_search import with_filter
from caa_downloader.ui.icons import line_icon
from caa_downloader.ui.theme import current_tokens


def _set(le: QtWidgets.QLineEdit, key: str, value: str):
    text = with_filter(le.text(), key, value)
    le.setText(text + (" " if text else ""))
    le.setFocus()


def build_filter_menu(le: QtWidgets.QLineEdit, tr, tags: Iterable[str] = (), sites: Iterable[str] = ()) -> QtWidgets.QMenu:
    menu = QtWidgets.QMenu(le)
    groups = [
        (tr("Status"), "status", ((tr("Completed"), "done"), (tr("Downloading"), "active"), (tr("Queued"), "waiting"),
                                  (tr("Paused"), "paused"), (tr("Error"), "error"))),
        (tr("Size"), "size", (("> 100 MB", ">100mb"), ("> 1 GB", ">1gb"), ("< 10 MB", "<10mb"))),
        (tr("Date added"), "date", ((tr("Today"), "today"), (tr("Yesterday"), "yesterday"),
                                    (tr("Last 7 days"), "week"), (tr("Last 30 days"), "month"))),
        (tr("Site"), "site", tuple((s, s) for s in sites)),
        (tr("Tag"), "tag", tuple((t, t) for t in tags)),
    ]
    for title, key, entries in groups:
        if entries:
            sub = menu.addMenu(title)
            for text, value in entries:
                sub.addAction(text.replace("&", "&&"), lambda k=key, v=value: _set(le, k, v))
    menu.addSeparator()
    menu.addAction(tr("Clear Filters"), le.clear)
    return menu


def attach_search_filters(le: QtWidgets.QLineEdit, tr, window: Callable[[], object]) -> QtGui.QAction:
    act = le.addAction(line_icon("sliders", current_tokens()["muted"], 16), QtWidgets.QLineEdit.TrailingPosition)
    act.setText(tr("Filters"))
    act.setToolTip(tr("Filters"))

    def show():
        win = window()
        menu = build_filter_menu(le, tr, win.known_tags() if hasattr(win, "known_tags") else (), win.frequent_sites())
        menu.exec(le.mapToGlobal(le.rect().bottomLeft()))
        menu.deleteLater()

    act.triggered.connect(show)
    return act
