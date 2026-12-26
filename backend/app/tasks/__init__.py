"""轻量后台任务管理器：用于文档批量向量化进度跟踪。

- 单进程内存态即可（个人版），任务随进程重启清空。
- 每个任务绑定 owner_id，查询时强制校验，避免越权查看他人进度。
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .manager import (
    _lock,
    _tasks,
    cleanup_done,
    create_task,
    get_task,
    is_cancelled,
    now,
    request_cancel,
    update,
)
from .model import Task, TaskCancelled

__all__ = [
    "Task",
    "TaskCancelled",
    "_lock",
    "_tasks",
    "cleanup_done",
    "create_task",
    "get_task",
    "is_cancelled",
    "now",
    "request_cancel",
    "update",
    "threading",
    "uuid",
    "dataclass",
    "field",
    "datetime",
    "timezone",
]
