# -*- coding: utf-8 -*-
"""Command line: add links and control queues, in the running application if there is one."""

import argparse
import json
import os
from typing import List, Optional, Tuple

from caa_downloader.constants import APP_NAME
from caa_downloader.utils import looks_like_url

PAYLOAD_PREFIX = "CLI "
_FLAGS = ("--add", "--start-queue", "--stop-queue", "--help", "-h")


def is_cli_call(argv: List[str]) -> bool:
    return any(a.split("=", 1)[0] in _FLAGS for a in argv)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog=APP_NAME, allow_abbrev=False, description="Add downloads and control queues from the command line.")
    p.add_argument("--add", metavar="URL", action="append", default=[], help="link to download; can be repeated")
    p.add_argument("--dir", metavar="FOLDER", default="", help="where to save the files")
    p.add_argument("--name", metavar="FILE", default="", help="file name (only with a single link)")
    p.add_argument("--connections", metavar="N", type=int, default=0, help="connections for these downloads (1-32)")
    p.add_argument("--queue", metavar="QUEUE", default="", help="name or id of the queue")
    p.add_argument("--paused", action="store_true", help="add without starting")
    p.add_argument("--silent", action="store_true", help="add at once, without a window")
    p.add_argument("--start-queue", metavar="QUEUE", nargs="?", const="main", default="", help="start a queue (default: main)")
    p.add_argument("--stop-queue", metavar="QUEUE", nargs="?", const="main", default="", help="stop a queue (default: main)")
    return p


def parse_cli(argv: List[str]) -> Tuple[Optional[dict], str]:
    """(request, error). Folders are resolved here because the running application has another current folder."""
    try:
        ns, _other = build_parser().parse_known_args(argv)
    except ValueError as e:
        return None, str(e)
    for url in ns.add:
        if not looks_like_url(url):
            return None, f"not a valid link: {url}"
    if ns.name and len(ns.add) != 1:
        return None, "--name needs exactly one --add"
    if ns.name and os.path.basename(ns.name) != ns.name:
        return None, "--name must not contain a folder; use --dir"
    if ns.connections and not 1 <= ns.connections <= 32:
        return None, "--connections must be between 1 and 32"
    if not (ns.add or ns.start_queue or ns.stop_queue):
        return None, "nothing to do; see --help"
    req = vars(ns)
    req["dir"] = os.path.abspath(ns.dir) if ns.dir else ""
    return req, ""


def encode_request(req: dict) -> str:
    return PAYLOAD_PREFIX + json.dumps(req, ensure_ascii=False)


def decode_request(line: str) -> Optional[dict]:
    try:
        req = json.loads(line[len(PAYLOAD_PREFIX):])
    except ValueError:
        return None
    return req if isinstance(req, dict) else None


def apply_request(win, req: dict) -> None:
    """Carry out a request in the main window of the running application."""
    mgr = win.mgr
    queues = {k: q for q in (mgr.list_queues() if hasattr(mgr, "list_queues") else [])
              for k in (q.id.lower(), q.name.lower())}

    def queue_args(name: str) -> tuple:
        q = queues.get(str(name).strip().lower())
        return (q.id,) if q is not None else (("main",) if queues else ())

    if req.get("stop_queue"):
        mgr.stop_queue(*queue_args(req["stop_queue"]))
    urls = [u for u in req.get("add") or [] if isinstance(u, str) and looks_like_url(u)]
    folder, name = str(req.get("dir") or ""), str(req.get("name") or "")
    if len(urls) == 1 and not req.get("silent") and not req.get("paused") and not folder and not req.get("queue"):
        win.open_cli_link(urls[0], name)
    else:
        extra = {"queue_name": queue_args(req["queue"])[0]} if req.get("queue") and queues else {}
        for url in urls:
            mgr.add_task(url, save_dir=folder, filename=name, title=name, paused=bool(req.get("paused")),
                         max_connections=int(req.get("connections") or 0),
                         immediate=not req.get("paused") and not req.get("queue"), **extra)
    if req.get("start_queue"):
        mgr.start_queue(*queue_args(req["start_queue"]))
