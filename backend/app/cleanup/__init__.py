"""数据自动清理：按保留天数清理过期审计/历史/日志/备份（同名包拆分，调用方零改动）。"""
from __future__ import annotations

from .common import (
    ALL_TARGETS,
    CONFIG_KEY,
    DB_TARGETS,
    DEFAULT_CONFIG,
    FILE_TARGETS,
    _backup_files,
    _human,
    _log_files,
    _set_last_run,
    _upload_stats,
    get_config,
    save_config,
)
from .execute import run
from .report import overview, preview

__all__ = [
    "CONFIG_KEY", "DEFAULT_CONFIG", "DB_TARGETS", "FILE_TARGETS", "ALL_TARGETS",
    "get_config", "save_config", "_backup_files", "_log_files", "_upload_stats", "_human",
    "overview", "preview", "run", "_set_last_run",
]
