# -*- coding: utf-8 -*-
"""Core domain models for download tasks, segments, and statuses."""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class TaskStatus:
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    COMPLETED = "completed"
    ERROR = "error"
    CANCELED = "canceled"


class EngineType:
    DIRECT = "direct"


@dataclass
class SegmentState:
    index: int
    start_byte: int
    end_byte: int
    downloaded: int = 0
    status: str = "pending"
    speed: float = 0.0

    @property
    def length(self) -> int:
        return max(0, self.end_byte - self.start_byte + 1)

    @property
    def remaining(self) -> int:
        return max(0, self.length - self.downloaded)

    @property
    def current_offset(self) -> int:
        return self.start_byte + self.downloaded

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "start_byte": self.start_byte,
            "end_byte": self.end_byte,
            "downloaded": self.downloaded,
            "status": self.status,
            "speed": self.speed,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SegmentState":
        return cls(
            index=int(d.get("seg_index", d.get("index", 0))),
            start_byte=int(d.get("start_byte", 0)),
            end_byte=int(d.get("end_byte", 0)),
            downloaded=int(d.get("downloaded", 0)),
            status=str(d.get("status") or "pending"),
            speed=float(d.get("speed") or 0.0),
        )


@dataclass
class DownloadTask:
    id: str
    url: str
    title: str = ""
    status: str = TaskStatus.QUEUED
    engine: str = EngineType.DIRECT
    mime_type: str = ""
    final_url: str = ""
    save_dir: str = ""
    queue_name: str = "main"
    queue_order: int = 0
    description: str = ""
    rate_limit_kbps: int = 0
    max_connections: int = 0
    format_profile: str = "best"
    filepath: str = ""
    last_temp_file: str = ""
    etag: str = ""
    last_modified: str = ""
    custom_headers_json: str = ""
    accept_ranges: bool = False
    is_playlist: bool = False
    n_entries: int = 0
    added_time: float = 0.0
    error_message: str = ""
    error_code: str = ""
    progress_percent: float = 0.0
    downloaded: int = 0
    total: int = 0
    speed: Optional[float] = None
    eta: Optional[int] = None
    notified: bool = False
    active_connections: int = 0
    segments_snapshot: List[Dict[str, Any]] = field(default_factory=list)
    connection_log: List[str] = field(default_factory=list)

    def append_log(self, message: str) -> None:
        msg = (message or "").strip()
        if not msg:
            return
        ts = time.strftime("%H:%M:%S")
        self.connection_log.append(f"[{ts}] {msg}")
        if len(self.connection_log) > 120:
            del self.connection_log[:-120]

    def to_db_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "url": self.url,
            "final_url": self.final_url,
            "title": self.title,
            "status": self.status,
            "engine": self.engine,
            "mime_type": self.mime_type,
            "save_dir": self.save_dir,
            "rate_limit_kbps": self.rate_limit_kbps,
            "max_connections": self.max_connections,
            "format_profile": self.format_profile,
            "filepath": self.filepath,
            "last_temp_file": self.last_temp_file,
            "etag": self.etag,
            "last_modified": self.last_modified,
            "custom_headers_json": self.custom_headers_json,
            "accept_ranges": self.accept_ranges,
            "is_playlist": self.is_playlist,
            "n_entries": self.n_entries,
            "added_time": self.added_time,
            "error_message": self.error_message,
            "error_code": self.error_code,
            "progress_percent": self.progress_percent,
            "downloaded": self.downloaded,
            "total": self.total,
            "queue_name": self.queue_name,
            "queue_order": self.queue_order,
            "description": self.description,
        }

    @classmethod
    def from_db_dict(cls, row: Dict[str, Any]) -> "DownloadTask":
        status = str(row.get("status") or TaskStatus.PAUSED)
        if status == TaskStatus.DOWNLOADING:
            status = TaskStatus.PAUSED
        return cls(
            id=str(row["id"]),
            url=str(row.get("url") or ""),
            final_url=str(row.get("final_url") or ""),
            title=str(row.get("title") or ""),
            status=status,
            engine=EngineType.DIRECT,
            mime_type=str(row.get("mime_type") or ""),
            save_dir=str(row.get("save_dir") or ""),
            queue_name="main",
            queue_order=int(row.get("queue_order") or 0),
            description=str(row.get("description") or ""),
            rate_limit_kbps=int(row.get("rate_limit_kbps") or 0),
            max_connections=int(row.get("max_connections") or 0),
            filepath=str(row.get("filepath") or ""),
            last_temp_file=str(row.get("last_temp_file") or ""),
            etag=str(row.get("etag") or ""),
            last_modified=str(row.get("last_modified") or ""),
            custom_headers_json=str(row.get("custom_headers_json") or ""),
            accept_ranges=bool(row.get("accept_ranges")),
            added_time=float(row.get("added_time") or 0.0),
            error_message=str(row.get("error_message") or ""),
            error_code=str(row.get("error_code") or ""),
            progress_percent=float(row.get("progress_percent") or 0.0),
            downloaded=int(row.get("downloaded") or 0),
            total=int(row.get("total") or 0),
            notified=(status in (TaskStatus.COMPLETED, TaskStatus.ERROR)),
        )
