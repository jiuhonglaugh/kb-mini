"""备份服务：后端与 backup/ 命令行工具的桥接层（同名包拆分，调用方零改动）。

管理界面通过本模块调用独立备份工具，避免把备份逻辑直接塞进 web 进程。
所有操作都经 subprocess 调用 `python -m backup.cli`，cwd 为 kb-app 根目录。
配置读写、备份触发、列举、远程测试、恢复都走这里。
"""
from __future__ import annotations

from .cli import (
    inspect,
    list_records,
    list_runs,
    restore,
    run_once,
    run_task,
    test_remote,
    test_remote_draft,
    validate,
)
from .common import (
    BACKUP_DIR,
    CONFIG_PATH,
    EXAMPLE_PATH,
    PROJECT_DIR,
    PYTHON,
    SCHED_PID_FILE,
    Config,
    _extract_cli_json,
    _friendly_err,
    _run_cli,
    _validate_config_file,
)
from .scheduler import (
    _pid_alive,
    _read_sched_pid,
    _stop_legacy_daemon,
    legacy_scheduler_status,
    recent_runs,
    scheduler_status,
    start_scheduler,
    stop_scheduler,
)
from .settings import delete_remote, get_config, save_config, save_remote

__all__ = [
    "PROJECT_DIR", "BACKUP_DIR", "CONFIG_PATH", "EXAMPLE_PATH", "SCHED_PID_FILE", "PYTHON", "Config",
    "_extract_cli_json", "_run_cli", "_validate_config_file", "_friendly_err",
    "get_config", "save_config", "save_remote", "delete_remote",
    "validate", "run_once", "run_task", "list_runs", "list_records", "inspect",
    "test_remote", "test_remote_draft", "restore",
    "_read_sched_pid", "_pid_alive", "legacy_scheduler_status", "_stop_legacy_daemon",
    "scheduler_status", "start_scheduler", "stop_scheduler", "recent_runs",
]
