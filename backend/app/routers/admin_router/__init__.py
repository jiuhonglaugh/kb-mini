"""管理路由包：按域拆为 设置 / 用户管理 / 系统配置 / 数据清理 / 备份与调度。

对外仍暴露同一个 ``router``（前缀 ``/api/admin``）与全部处理函数名，调用方无需改动。
"""
from __future__ import annotations

from fastapi import APIRouter

from . import backup, data_cleanup, settings, system_config, users
from .backup import (
    backup_delete_remote,
    backup_get_config,
    backup_inspect,
    backup_list,
    backup_records,
    backup_restore,
    backup_run,
    backup_run_task,
    backup_save_config,
    backup_save_remote,
    backup_scheduler_start,
    backup_scheduler_status,
    backup_scheduler_stop,
    backup_test_remote,
    backup_validate,
    scheduler_status,
)
from .common import (
    _admin,
    _assert_can_touch,
    _creator_name,
    _resolve_key,
    _user_mgr,
    _user_out,
)
from .data_cleanup import (
    cleanup_get_config,
    cleanup_overview,
    cleanup_preview,
    cleanup_run,
    cleanup_save_config,
)
from .settings import (
    embedding_models,
    embedding_test,
    get_settings,
    llm_models,
    llm_test,
    settings_mismatch,
    update_settings,
)
from .system_config import (
    mcp_access_get,
    mcp_access_save,
    sandbox_get_config,
    sandbox_save_config,
    system_config_export,
    system_config_get,
    system_config_history,
    system_config_reset,
    system_config_rollback,
    system_config_save,
)
from .users import (
    create_user,
    delete_user,
    list_users,
    reset_password,
    set_user_disabled,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
# 注册顺序与原单文件保持一致
router.include_router(settings.router)
router.include_router(users.router)
router.include_router(system_config.router)
router.include_router(data_cleanup.router)
router.include_router(backup.router)

__all__ = [
    "router",
    "get_settings",
    "update_settings",
    "settings_mismatch",
    "llm_models",
    "embedding_models",
    "embedding_test",
    "llm_test",
    "list_users",
    "create_user",
    "delete_user",
    "set_user_disabled",
    "reset_password",
    "sandbox_get_config",
    "sandbox_save_config",
    "mcp_access_get",
    "mcp_access_save",
    "system_config_get",
    "system_config_save",
    "system_config_reset",
    "system_config_rollback",
    "system_config_history",
    "system_config_export",
    "cleanup_overview",
    "cleanup_get_config",
    "cleanup_save_config",
    "cleanup_preview",
    "cleanup_run",
    "backup_get_config",
    "backup_save_config",
    "backup_validate",
    "backup_run",
    "backup_run_task",
    "backup_list",
    "backup_records",
    "backup_inspect",
    "backup_save_remote",
    "backup_delete_remote",
    "backup_test_remote",
    "backup_restore",
    "backup_scheduler_status",
    "backup_scheduler_start",
    "backup_scheduler_stop",
    "scheduler_status",
    "_admin",
    "_user_mgr",
    "_assert_can_touch",
    "_resolve_key",
    "_creator_name",
    "_user_out",
]
