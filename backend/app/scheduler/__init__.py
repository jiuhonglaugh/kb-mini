"""统一调度器：进程内单一调度线程 + 有界工作队列。

替代原来的两套后台调度：
- cleanup.py 自带的守护线程（每日到点清理）
- backup/cli.py schedule 独立守护进程（定时备份，需另起进程 + PID 文件）

职责：
1) 调度线程按固定节拍（默认 15s，KB_SCHEDULER_TICK 可调）判定到点任务：
   - 每日自动清理（cleanup 配置 enabled / run_time）
   - 各备份目标（backup 配置 remotes[].schedule：daily / interval / run_on_start）
2) 到点或网页触发的大任务（入库 / ZIP 导入 / 重建索引 / 备份 / 清理）统一提交到本队列，
   由固定数量的工作线程（默认 2，KB_SCHEDULER_WORKERS 可调）按 FIFO 执行，
   避免同时压满向量化服务与磁盘。
3) 作业状态与最近历史保存在内存（个人版单进程，重启清空）。持久化状态只有三处：
   - 定时备份启用开关：app_meta.scheduler_backup
   - 各备份目标上次执行时间：DATA_DIR/scheduler_state.json（与 backup.cli schedule 文件格式一致）
   - 清理上次执行时间：cleanup 配置自身 last_run
"""
from .backup import (
    _load_state,
    _run_on_start_backups,
    _save_state,
    _state_path,
    _submit_backup,
    _task_due,
    _tick_backup,
    backup_schedule_enabled,
    backup_schedule_state,
    set_backup_schedule_enabled,
)
from .common import (
    APP_META_KEY,
    HISTORY_LIMIT,
    KIND_LABELS,
    MAX_WORKERS,
    STATE_FILE,
    TICK_SECONDS,
    Job,
    _brief,
    _finish,
    _trim_locked,
    now,
)
from .loop import _loop, _tick_cleanup, tick
from .queue import (
    _worker,
    cancel_queued_for_task,
    get_job,
    is_running,
    list_jobs,
    start,
    stop,
    submit,
)
from .status import status

__all__ = [
    "TICK_SECONDS", "MAX_WORKERS", "HISTORY_LIMIT", "APP_META_KEY", "STATE_FILE",
    "KIND_LABELS", "Job", "now",
    "is_running", "start", "stop", "submit", "get_job", "list_jobs",
    "cancel_queued_for_task", "_trim_locked", "_worker", "_finish", "_brief",
    "_loop", "tick", "_tick_cleanup",
    "_state_path", "_load_state", "_save_state", "_task_due", "_tick_backup",
    "_submit_backup", "_run_on_start_backups",
    "backup_schedule_state", "backup_schedule_enabled", "set_backup_schedule_enabled",
    "status",
]

_SHARED_GLOBALS = frozenset({
    "_lock", "_cv", "_pending", "_jobs", "_stop", "_thread", "_workers", "_gen",
    "_last_cleanup_date",
})


def __getattr__(name):
    """共享队列状态由 common 持有，动态透传以兼容 `scheduler._jobs` 等旧访问。"""
    if name in _SHARED_GLOBALS:
        from . import common
        return getattr(common, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | _SHARED_GLOBALS)
