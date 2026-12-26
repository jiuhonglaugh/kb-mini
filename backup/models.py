"""备份产物的数据模型。

每次备份产生一个 BackupRun，包含若干 Artifact（sqlite 快照 / pg_dump / 文件包）。
本地与每个远程都按 artifact 的 kind 分组套用保留策略。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path


@dataclass
class Artifact:
    kind: str      # sqlite | postgres | files-<name>
    filename: str  # 落盘文件名
    path: Path     # 本地绝对路径
    size: int = 0
    sha256: str = ""

    def finish(self) -> None:
        """计算大小与校验和。"""
        self.size = self.path.stat().st_size
        h = hashlib.sha256()
        with self.path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        self.sha256 = h.hexdigest()

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "filename": self.filename,
            "size": self.size,
            "sha256": self.sha256,
        }


@dataclass
class BackupRun:
    run_id: str
    created_at: str
    artifacts: list[Artifact] = field(default_factory=list)
    status: str = "ok"
    error: str = ""
    task_name: str = "手动备份"   # 任务名称：手动 / 定时 / 自定义
    trigger: str = "manual"       # manual | schedule | startup
    started_at: str = ""
    finished_at: str = ""
    targets: list[dict] = field(default_factory=list)  # 每个目标的落地记录（本地/远程）
    logs: list[str] = field(default_factory=list)      # 备份日志行

    def manifest(self) -> dict:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "status": self.status,
            "error": self.error,
            "task_name": self.task_name,
            "trigger": self.trigger,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "targets": self.targets,
            "logs": self.logs,
            "artifacts": [a.to_dict() for a in self.artifacts],
        }

    def write_manifest(self, path: Path) -> None:
        path.write_text(json.dumps(self.manifest(), ensure_ascii=False, indent=2), encoding="utf-8")


def group_key(kind: str) -> str:
    """保留策略分组键：sqlite/postgres 各自一组，files-* 归到 files 一组。"""
    if kind.startswith("files-"):
        return "files"
    return kind


def new_run_id(fmt: str) -> str:
    return datetime.now().strftime(fmt)
