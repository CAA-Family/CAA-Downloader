# -*- coding: utf-8 -*-
"""Crash-safe SQLite (WAL mode) persistence for tasks, segments, and history."""

import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List

from caa_downloader.constants import HISTORY_CAP
from caa_downloader.storage.logger import get_logger

log = get_logger("storage.database")

_TASK_MIGRATIONS = (
    ("save_dir", "TEXT NOT NULL DEFAULT ''"),
    ("max_connections", "INTEGER NOT NULL DEFAULT 0"),
    ("etag", "TEXT NOT NULL DEFAULT ''"),
    ("last_modified", "TEXT NOT NULL DEFAULT ''"),
    ("custom_headers_json", "TEXT NOT NULL DEFAULT ''"),
    ("accept_ranges", "INTEGER NOT NULL DEFAULT 0"),
    ("queue_order", "INTEGER NOT NULL DEFAULT 0"),
    ("description", "TEXT NOT NULL DEFAULT ''"),
)


class StateDatabase:
    """Thread-safe SQLite store with WAL journal mode for tasks, segments, and download history."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.execute("PRAGMA temp_store=MEMORY;")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id                  TEXT PRIMARY KEY,
                    url                 TEXT NOT NULL,
                    final_url           TEXT NOT NULL DEFAULT '',
                    title               TEXT NOT NULL DEFAULT '',
                    status              TEXT NOT NULL DEFAULT 'queued',
                    engine              TEXT NOT NULL DEFAULT '',
                    mime_type           TEXT NOT NULL DEFAULT '',
                    save_dir            TEXT NOT NULL DEFAULT '',
                    rate_limit_kbps     INTEGER NOT NULL DEFAULT 0,
                    max_connections     INTEGER NOT NULL DEFAULT 0,
                    format_profile      TEXT NOT NULL DEFAULT 'best',
                    filepath            TEXT NOT NULL DEFAULT '',
                    last_temp_file      TEXT NOT NULL DEFAULT '',
                    etag                TEXT NOT NULL DEFAULT '',
                    last_modified       TEXT NOT NULL DEFAULT '',
                    custom_headers_json TEXT NOT NULL DEFAULT '',
                    accept_ranges       INTEGER NOT NULL DEFAULT 0,
                    is_playlist         INTEGER NOT NULL DEFAULT 0,
                    n_entries           INTEGER NOT NULL DEFAULT 0,
                    added_time          REAL NOT NULL DEFAULT 0.0,
                    updated_time        REAL NOT NULL DEFAULT 0.0,
                    error_message       TEXT NOT NULL DEFAULT '',
                    error_code          TEXT NOT NULL DEFAULT '',
                    progress_percent    REAL NOT NULL DEFAULT 0.0,
                    downloaded          INTEGER NOT NULL DEFAULT 0,
                    total               INTEGER NOT NULL DEFAULT 0,
                    queue_name          TEXT NOT NULL DEFAULT 'main',
                    queue_order         INTEGER NOT NULL DEFAULT 0,
                    description         TEXT NOT NULL DEFAULT ''
                );
                """
            )
            # Safe idempotent migrations for pre-Phase-1 databases
            existing_cols = {row[1] for row in cur.execute("PRAGMA table_info(tasks);").fetchall()}
            for col_name, col_def in _TASK_MIGRATIONS:
                if col_name not in existing_cols:
                    cur.execute(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_def};")
                    log.info("Migrated SQLite tasks table: added column %s", col_name)

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS segments (
                    task_id    TEXT NOT NULL,
                    seg_index  INTEGER NOT NULL,
                    start_byte INTEGER NOT NULL,
                    end_byte   INTEGER NOT NULL,
                    downloaded INTEGER NOT NULL DEFAULT 0,
                    status     TEXT NOT NULL DEFAULT 'pending',
                    PRIMARY KEY (task_id, seg_index),
                    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    seq           INTEGER PRIMARY KEY AUTOINCREMENT,
                    id            TEXT NOT NULL,
                    url           TEXT NOT NULL,
                    title         TEXT NOT NULL DEFAULT '',
                    filepath      TEXT NOT NULL DEFAULT '',
                    status        TEXT NOT NULL DEFAULT '',
                    timestamp     REAL NOT NULL DEFAULT 0.0,
                    duration      REAL,
                    error_message TEXT,
                    is_playlist   INTEGER
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS queues (
                    id                  TEXT PRIMARY KEY,
                    name                TEXT NOT NULL,
                    max_concurrent      INTEGER NOT NULL DEFAULT 2,
                    speed_limit_kbps    INTEGER NOT NULL DEFAULT 0,
                    running             INTEGER NOT NULL DEFAULT 1,
                    sched_start_enabled INTEGER NOT NULL DEFAULT 0,
                    sched_start_time    TEXT NOT NULL DEFAULT '02:00',
                    sched_stop_enabled  INTEGER NOT NULL DEFAULT 0,
                    sched_stop_time     TEXT NOT NULL DEFAULT '07:00',
                    repeat_days         TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6',
                    post_action         TEXT NOT NULL DEFAULT 'none',
                    is_builtin          INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            q_count = cur.execute("SELECT COUNT(*) FROM queues;").fetchone()[0]
            if q_count == 0:
                cur.executemany(
                    """
                    INSERT INTO queues (
                        id, name, max_concurrent, speed_limit_kbps, running,
                        sched_start_enabled, sched_start_time, sched_stop_enabled, sched_stop_time,
                        repeat_days, post_action, is_builtin
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    [
                        ("main", "Main Queue", 2, 0, 1, 0, "02:00", 0, "07:00", "0,1,2,3,4,5,6", "none", 1),
                        ("night", "Night Queue", 2, 0, 0, 0, "02:00", 0, "07:00", "0,1,2,3,4,5,6", "none", 0),
                    ],
                )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_added ON tasks(added_time);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_segments_task ON segments(task_id);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_history_ts ON history(timestamp);")
            self._conn.commit()

    def get_journal_mode(self) -> str:
        with self._lock:
            row = self._conn.execute("PRAGMA journal_mode;").fetchone()
            return str(row[0]).lower() if row else ""

    # ---------- Tasks ----------

    def upsert_task(self, data: Dict[str, Any]):
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tasks (
                    id, url, final_url, title, status, engine, mime_type, save_dir,
                    rate_limit_kbps, max_connections, format_profile, filepath, last_temp_file,
                    etag, last_modified, custom_headers_json, accept_ranges,
                    is_playlist, n_entries, added_time, updated_time,
                    error_message, error_code, progress_percent, downloaded, total, queue_name, queue_order, description
                ) VALUES (
                    :id, :url, :final_url, :title, :status, :engine, :mime_type, :save_dir,
                    :rate_limit_kbps, :max_connections, :format_profile, :filepath, :last_temp_file,
                    :etag, :last_modified, :custom_headers_json, :accept_ranges,
                    :is_playlist, :n_entries, :added_time, :updated_time,
                    :error_message, :error_code, :progress_percent, :downloaded, :total, :queue_name, :queue_order, :description
                )
                ON CONFLICT(id) DO UPDATE SET
                    url                 = excluded.url,
                    final_url           = excluded.final_url,
                    title               = excluded.title,
                    status              = excluded.status,
                    engine              = excluded.engine,
                    mime_type           = excluded.mime_type,
                    save_dir            = excluded.save_dir,
                    rate_limit_kbps     = excluded.rate_limit_kbps,
                    max_connections     = excluded.max_connections,
                    format_profile      = excluded.format_profile,
                    filepath            = excluded.filepath,
                    last_temp_file      = excluded.last_temp_file,
                    etag                = excluded.etag,
                    last_modified       = excluded.last_modified,
                    custom_headers_json = excluded.custom_headers_json,
                    accept_ranges       = excluded.accept_ranges,
                    is_playlist         = excluded.is_playlist,
                    n_entries           = excluded.n_entries,
                    updated_time        = excluded.updated_time,
                    error_message       = excluded.error_message,
                    error_code          = excluded.error_code,
                    progress_percent    = excluded.progress_percent,
                    downloaded          = excluded.downloaded,
                    total               = excluded.total,
                    queue_name          = excluded.queue_name,
                    queue_order         = excluded.queue_order,
                    description         = excluded.description;
                """,
                {
                    "id": str(data["id"]),
                    "url": str(data.get("url") or ""),
                    "final_url": str(data.get("final_url") or ""),
                    "title": str(data.get("title") or ""),
                    "status": str(data.get("status") or "queued"),
                    "engine": str(data.get("engine") or ""),
                    "mime_type": str(data.get("mime_type") or ""),
                    "save_dir": str(data.get("save_dir") or ""),
                    "rate_limit_kbps": int(data.get("rate_limit_kbps") or 0),
                    "max_connections": int(data.get("max_connections") or 0),
                    "format_profile": str(data.get("format_profile") or "best"),
                    "filepath": str(data.get("filepath") or ""),
                    "last_temp_file": str(data.get("last_temp_file") or ""),
                    "etag": str(data.get("etag") or ""),
                    "last_modified": str(data.get("last_modified") or ""),
                    "custom_headers_json": str(data.get("custom_headers_json") or ""),
                    "accept_ranges": 1 if data.get("accept_ranges") else 0,
                    "is_playlist": 1 if data.get("is_playlist") else 0,
                    "n_entries": int(data.get("n_entries") or 0),
                    "added_time": float(data.get("added_time") or now),
                    "updated_time": now,
                    "error_message": str(data.get("error_message") or ""),
                    "error_code": str(data.get("error_code") or ""),
                    "progress_percent": float(data.get("progress_percent") or 0.0),
                    "downloaded": int(data.get("downloaded") or 0),
                    "total": int(data.get("total") or 0),
                    "queue_name": str(data.get("queue_name") or "main"),
                    "queue_order": int(data.get("queue_order") or 0),
                    "description": str(data.get("description") or ""),
                },
            )
            self._conn.commit()

    def delete_task(self, task_id: str):
        with self._lock:
            self._conn.execute("DELETE FROM segments WHERE task_id = ?;", (task_id,))
            self._conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
            self._conn.commit()

    def load_tasks(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks ORDER BY added_time ASC;"
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_playlist"] = bool(d.get("is_playlist"))
                d["accept_ranges"] = bool(d.get("accept_ranges"))
                out.append(d)
            return out

    # ---------- Segments ----------

    def save_segments(self, task_id: str, segments: List[Dict[str, Any]]):
        """Atomically replace persisted segment ranges for a task."""
        with self._lock:
            self._conn.execute("DELETE FROM segments WHERE task_id = ?;", (task_id,))
            if segments:
                self._conn.executemany(
                    """
                    INSERT INTO segments (task_id, seg_index, start_byte, end_byte, downloaded, status)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    [
                        (
                            task_id,
                            int(seg.get("index", idx)),
                            int(seg.get("start_byte", 0)),
                            int(seg.get("end_byte", 0)),
                            int(seg.get("downloaded", 0)),
                            str(seg.get("status") or "pending"),
                        )
                        for idx, seg in enumerate(segments)
                    ],
                )
            self._conn.commit()

    def load_segments(self, task_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT seg_index, start_byte, end_byte, downloaded, status "
                "FROM segments WHERE task_id = ? ORDER BY seg_index ASC;",
                (task_id,),
            ).fetchall()
            return [
                {
                    "index": int(r["seg_index"]),
                    "start_byte": int(r["start_byte"]),
                    "end_byte": int(r["end_byte"]),
                    "downloaded": int(r["downloaded"]),
                    "status": str(r["status"]),
                }
                for r in rows
            ]

    def clear_segments(self, task_id: str):
        with self._lock:
            self._conn.execute("DELETE FROM segments WHERE task_id = ?;", (task_id,))
            self._conn.commit()

    # ---------- Queues ----------

    def load_queues(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM queues ORDER BY is_builtin DESC, rowid ASC;"
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["running"] = bool(d.get("running", 1))
                d["sched_start_enabled"] = bool(d.get("sched_start_enabled", 0))
                d["sched_stop_enabled"] = bool(d.get("sched_stop_enabled", 0))
                d["is_builtin"] = bool(d.get("is_builtin", 0))
                out.append(d)
            return out

    def upsert_queue(self, data: Dict[str, Any]):
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO queues (
                    id, name, max_concurrent, speed_limit_kbps, running,
                    sched_start_enabled, sched_start_time, sched_stop_enabled, sched_stop_time,
                    repeat_days, post_action, is_builtin
                ) VALUES (
                    :id, :name, :max_concurrent, :speed_limit_kbps, :running,
                    :sched_start_enabled, :sched_start_time, :sched_stop_enabled, :sched_stop_time,
                    :repeat_days, :post_action, :is_builtin
                )
                ON CONFLICT(id) DO UPDATE SET
                    name                = excluded.name,
                    max_concurrent      = excluded.max_concurrent,
                    speed_limit_kbps    = excluded.speed_limit_kbps,
                    running             = excluded.running,
                    sched_start_enabled = excluded.sched_start_enabled,
                    sched_start_time    = excluded.sched_start_time,
                    sched_stop_enabled  = excluded.sched_stop_enabled,
                    sched_stop_time     = excluded.sched_stop_time,
                    repeat_days         = excluded.repeat_days,
                    post_action         = excluded.post_action,
                    is_builtin          = excluded.is_builtin;
                """,
                {
                    "id": str(data["id"]),
                    "name": str(data.get("name") or data["id"]),
                    "max_concurrent": max(1, min(10, int(data.get("max_concurrent") or 2))),
                    "speed_limit_kbps": max(0, int(data.get("speed_limit_kbps") or 0)),
                    "running": 1 if data.get("running", True) else 0,
                    "sched_start_enabled": 1 if data.get("sched_start_enabled") else 0,
                    "sched_start_time": str(data.get("sched_start_time") or "02:00"),
                    "sched_stop_enabled": 1 if data.get("sched_stop_enabled") else 0,
                    "sched_stop_time": str(data.get("sched_stop_time") or "07:00"),
                    "repeat_days": str(data.get("repeat_days") if data.get("repeat_days") is not None else "0,1,2,3,4,5,6"),
                    "post_action": str(data.get("post_action") or "none"),
                    "is_builtin": 1 if data.get("is_builtin") else 0,
                },
            )
            self._conn.commit()

    def delete_queue(self, queue_id: str):
        if queue_id == "main":
            return
        with self._lock:
            self._conn.execute("UPDATE tasks SET queue_name = 'main' WHERE queue_name = ?;", (queue_id,))
            self._conn.execute("DELETE FROM queues WHERE id = ? AND is_builtin = 0;", (queue_id,))
            self._conn.commit()

    # ---------- History ----------

    def add_history(self, entry: Dict[str, Any], cap: int = HISTORY_CAP):
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO history (
                    id, url, title, filepath, status, timestamp, duration, error_message, is_playlist
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    str(entry.get("id") or ""),
                    str(entry.get("url") or ""),
                    str(entry.get("title") or ""),
                    str(entry.get("filepath") or ""),
                    str(entry.get("status") or ""),
                    float(entry.get("timestamp") or time.time()),
                    entry.get("duration"),
                    entry.get("error_message"),
                    None if entry.get("is_playlist") is None else (1 if entry.get("is_playlist") else 0),
                ),
            )
            self._conn.execute(
                """
                DELETE FROM history
                WHERE seq NOT IN (
                    SELECT seq FROM history ORDER BY seq DESC LIMIT ?
                );
                """,
                (int(cap),),
            )
            self._conn.commit()

    def read_history(self, limit: int = HISTORY_CAP) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, url, title, filepath, status, timestamp, duration, error_message, is_playlist
                FROM (
                    SELECT * FROM history ORDER BY seq DESC LIMIT ?
                )
                ORDER BY seq ASC;
                """,
                (int(limit),),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if d["is_playlist"] is not None:
                    d["is_playlist"] = bool(d["is_playlist"])
                out.append(d)
            return out

    def clear_history(self):
        with self._lock:
            self._conn.execute("DELETE FROM history;")
            self._conn.commit()

    def migrate_legacy_history(self, history_json_path: str):
        """One-time migration from legacy history.json into SQLite history table."""
        if not history_json_path or not os.path.isfile(history_json_path):
            return
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) FROM history;").fetchone()[0]
            if count > 0:
                return
            try:
                with open(history_json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, list):
                    return
                for item in data[-HISTORY_CAP:]:
                    if isinstance(item, dict):
                        self._conn.execute(
                            """
                            INSERT INTO history (
                                id, url, title, filepath, status, timestamp, duration, error_message, is_playlist
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                            """,
                            (
                                str(item.get("id") or ""),
                                str(item.get("url") or ""),
                                str(item.get("title") or ""),
                                str(item.get("filepath") or ""),
                                str(item.get("status") or ""),
                                float(item.get("timestamp") or 0.0),
                                item.get("duration"),
                                item.get("error_message"),
                                None if item.get("is_playlist") is None else (1 if item.get("is_playlist") else 0),
                            ),
                        )
                self._conn.commit()
                log.info("Migrated %d legacy history records from %s", len(data[-HISTORY_CAP:]), history_json_path)
            except Exception as e:
                log.warning("Legacy history migration skipped: %s", e)

    def close(self):
        with self._lock:
            try:
                self._conn.commit()
                self._conn.close()
            except Exception:
                pass
