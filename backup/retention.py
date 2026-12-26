"""保留策略：按 kind 分组，保留最新 max_count 个，并清理超过 max_days 天的。

本地目录结构：
    backup_root/
        sqlite/   <run_id>-kb.sqlite3
        postgres/ <run_id>-kb.dump
        files/    <run_id>-uploads.tar.gz
        manifests/<run_id>.json

远程路径结构（各适配器统一）：
    <base>/sqlite/<filename>
    <base>/postgres/<filename>
    <base>/files/<filename>
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from .config import Retention
from .models import group_key, Artifact

# 本地文件名前缀形如 20261220-110000-xxx，取第一段解析时间
FMT_FALLBACK = "%Y%m%d-%H%M%S"


def _parse_run_ts(name: str, fmt: str) -> datetime | None:
    # run_id 是文件名第一段（用 '-' 连接，但时间戳本身也含 '-'）。
    # 约定文件名 = <timestamp>-rest，timestamp 固定长度；尝试从最长前缀匹配。
    for cut in range(len(name), 0, -1):
        candidate = name[:cut]
        try:
            return datetime.strptime(candidate, fmt)
        except ValueError:
            continue
    return None


def prune_local(root: Path, retention_by_kind: dict[str, Retention], fmt: str,
                keep_manifest: bool = True) -> list[str]:
    """清理本地各 kind 目录，返回被删除的相对路径列表。"""
    removed: list[str] = []
    for kind, ret in retention_by_kind.items():
        d = root / kind
        if not d.exists():
            continue
        files = [p for p in d.iterdir() if p.is_file()]
        # 按修改时间排序（备份产物创建后不再改），新→旧
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        now = datetime.now()
        for idx, p in enumerate(files):
            drop = False
            if idx >= ret.max_count:
                drop = True
            if ret.max_days > 0:
                ts = _parse_run_ts(p.name, fmt)
                if ts and now - ts > timedelta(days=ret.max_days):
                    drop = True
            if drop:
                p.unlink()
                removed.append(str(p.relative_to(root)))
    # 清理孤立 manifest（对应 run 已无任何产物）
    if keep_manifest and (root / "manifests").exists():
        # 产物文件名形如 <run_id>-<rest>，manifest 文件名即 <run_id>.json。
        # 只要某 run_id 还有任一产物存活，其 manifest 就要保留。
        artifact_names: list[str] = []
        for kind in retention_by_kind:
            d = root / kind
            if d.exists():
                artifact_names.extend(p.name for p in d.iterdir() if p.is_file())
        for mf in (root / "manifests").glob("*.json"):
            run_id = mf.stem
            if not any(n.startswith(run_id + "-") for n in artifact_names):
                mf.unlink()
                removed.append(str(mf.relative_to(root)))
    return removed


def select_remote_prune(items: list[dict], ret: Retention, fmt: str) -> list[str]:
    """给定远程对象列表 [{key, name, mtime?}]，返回应删除的 key 列表。

    远程对象按 name 里的时间戳排序（新→旧）；无 mtime 时用文件名解析。
    """
    parsed = []
    for it in items:
        ts = _parse_run_ts(it["name"], fmt)
        parsed.append((ts or datetime.min, it))
    # 用 run 前缀 + 名称做稳定排序，时间相同时按 key 倒序
    parsed.sort(key=lambda x: (x[0], x[1]["key"]), reverse=True)
    now = datetime.now()
    to_delete: list[str] = []
    for idx, (ts, it) in enumerate(parsed):
        drop = idx >= ret.max_count
        if ret.max_days > 0 and ts != datetime.min and now - ts > timedelta(days=ret.max_days):
            drop = True
        if drop:
            to_delete.append(it["key"])
    return to_delete


def local_kind_dirs(root: Path) -> dict[str, Path]:
    return {k: root / k for k in ("sqlite", "postgres", "files")}
