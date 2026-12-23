# -*- coding: utf-8 -*-
"""Search text of the download list: plain words plus filters such as `status:error site:example.com size:>100mb`."""

import datetime
import os
import re
from functools import lru_cache
from typing import Callable, Dict, List, Optional, Tuple

from caa_downloader.core.models import TaskStatus
from caa_downloader.core.net_rules import host_matches, host_of

_S = TaskStatus
_STATUS = {
    "done": (_S.COMPLETED,), "completed": (_S.COMPLETED,), "active": (_S.DOWNLOADING,), "downloading": (_S.DOWNLOADING,),
    "waiting": (_S.QUEUED,), "queued": (_S.QUEUED,), "paused": (_S.PAUSED,), "canceled": (_S.CANCELED,),
    "stopped": (_S.PAUSED, _S.CANCELED), "error": (_S.ERROR,),
    "unfinished": (_S.DOWNLOADING, _S.QUEUED, _S.PAUSED, _S.CANCELED, _S.ERROR),
}
_UNITS = {"": 1, "b": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}
_SIZE = r"(\d+(?:\.\d+)?)\s*([kmgt]?)b?"
KEYS = ("status", "site", "ext", "size", "date", "tag")


def _parse_size(text: str) -> Optional[Tuple[float, float]]:
    def value(num, unit):
        return float(num) * _UNITS[unit]

    m = re.fullmatch(rf"([<>])?{_SIZE}", text)
    if m:
        n = value(m.group(2), m.group(3))
        return (0, n) if m.group(1) == "<" else (n, float("inf"))
    m = re.fullmatch(rf"{_SIZE}-{_SIZE}", text)
    return (value(m.group(1), m.group(2)), value(m.group(3), m.group(4))) if m else None


def _parse_date(text: str, today: datetime.date) -> Optional[Tuple[datetime.date, datetime.date]]:
    day = datetime.timedelta(days=1)
    named = {"today": (today, today), "yesterday": (today - day, today - day), "week": (today - 6 * day, today),
             "month": (today - 29 * day, today)}
    if text in named:
        return named[text]
    m = re.fullmatch(r"([<>])?(\d{4}-\d{1,2}(?:-\d{1,2})?)", text)
    if not m:
        return None
    parts = [int(x) for x in m.group(2).split("-")]
    try:
        first = datetime.date(parts[0], parts[1], parts[2] if len(parts) == 3 else 1)
    except ValueError:
        return None
    last = first
    if len(parts) == 2:
        last = (first.replace(day=28) + 4 * day).replace(day=1) - day
    if m.group(1) == ">":
        return first, datetime.date.max
    if m.group(1) == "<":
        return datetime.date.min, last
    return first, last


@lru_cache(maxsize=32)
def _parse(query: str, today: datetime.date) -> Tuple[str, Tuple[Tuple[str, object], ...]]:
    words, filters = [], []
    for token in re.findall(r'\w+:"[^"]*"|\S+', query.lower()):
        key, sep, value = token.partition(":")
        value = value.strip('"')
        parsed = None
        if sep and value and key in KEYS:
            if key == "status":
                parsed = _STATUS.get(value)
            elif key == "size":
                parsed = _parse_size(value)
            elif key == "date":
                parsed = _parse_date(value, today)
            elif key == "ext":
                parsed = tuple("." + e.lstrip(".") for e in value.split(",") if e.strip("."))
            else:
                parsed = value
        if parsed:
            filters.append((key, parsed))
        else:
            words.append(token)  # unknown or half-typed filters are searched for as text
    return " ".join(words), tuple(filters)


def task_tags(meta: Dict[str, object]) -> List[str]:
    tags = meta.get("_caa_tags")
    return [str(t) for t in tags] if isinstance(tags, list) else []


def matches_query(task, query: str, tags_of: Callable[[object], List[str]] = lambda t: []) -> bool:
    query = (query or "").strip()
    if not query:
        return True
    text, filters = _parse(query, datetime.date.today())
    if text and not any(text in (s or "").lower() for s in (task.title, task.url, task.filepath)):
        return False
    for key, want in filters:
        if key == "status":
            ok = task.status in want
        elif key == "site":
            ok = any(host_matches(host_of(u), want) or want in host_of(u) for u in (task.url, task.final_url) if u)
        elif key == "ext":
            name = (task.filepath or task.title or "").lower()
            ok = os.path.splitext(name)[1] in want or (task.url or "").lower().split("?", 1)[0].endswith(want)
        elif key == "size":
            size = task.total or task.downloaded or 0
            ok = size > 0 and want[0] <= size <= want[1]
        elif key == "date":
            ok = bool(task.added_time) and want[0] <= datetime.date.fromtimestamp(task.added_time) <= want[1]
        else:
            ok = any(want == t.lower() for t in tags_of(task))
        if not ok:
            return False
    return True


def with_filter(query: str, key: str, value: str) -> str:
    """The query with this filter set, replacing another one of the same kind; "" removes it."""
    rest = " ".join(t for t in re.findall(r'\w+:"[^"]*"|\S+', query) if not t.lower().startswith(key + ":"))
    if not value:
        return rest
    value = f'"{value}"' if " " in value else value
    return f"{rest} {key}:{value}".strip()
