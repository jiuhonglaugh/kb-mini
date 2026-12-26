"""三层配置 · 第二层「系统运行参数」：管理员在界面上改，落库、立即热生效、可回滚、留审计。

三层约定（与「个人设置」`settings_store`、「环境变量」`config` 的分工）：
1. 进程身份与机密（KB_DB_PATH / JWT_SECRET / SERVER_PORT ...）：只留在环境变量，改完必须重启，
   不开放给界面，这里仅以只读清单 `ENV_ONLY` 列出，用于「生效值导出」与排障；
2. 系统运行参数（本模块）：存 `sys_config`（app_meta 表里 key='sys_config'），
   管理员在「系统设置 → 系统参数」改，**改完即时生效**，写入前做范围校验，改完记历史、可一键回滚；
3. 用户级 / 知识库级：`settings_store`（个人设置）与知识库绑定字段，优先级高于本层。

.env 里的同名项降级为「首次启动的默认值」（`defaults()` 在 `load()` 时抓取的快照）。
热生效靠两点：所有消费方都是调用时 `getattr(settings, key, ...)` 取当前值（没有 import 时缓存常量），
且全进程共享同一个 `settings` 单例——这里用 `object.__setattr__` 原地改写它。
"""
from .common import (
    ENV_ONLY,
    GROUPS,
    HISTORY_KEY,
    HISTORY_LIMIT,
    SPEC,
    _MCP_KEYS,
    _SECRET_FIELDS,
    _history_raw,
    _jsonable,
    _mask,
    _push_history,
    _s,
    history,
)
from .display import _env_only_values, export_effective, log_effective, state
from .read import (
    _apply,
    _current,
    _env_default,
    _read_overrides,
    defaults,
    effective,
    load,
    overridden_keys,
)
from .validate import _check_range, _validate
from .write import _apply_and_record, _fire_hooks, reset, rollback, update

__all__ = [
    "ENV_ONLY", "GROUPS", "HISTORY_KEY", "HISTORY_LIMIT", "SPEC",
    "_MCP_KEYS", "_SECRET_FIELDS", "_s", "_jsonable", "_mask",
    "_history_raw", "history", "_push_history",
    "_read_overrides", "_env_default", "_current", "load", "_apply",
    "defaults", "overridden_keys", "effective",
    "_validate", "_check_range",
    "_fire_hooks", "_apply_and_record", "_env_only_values",
    "update", "reset", "rollback", "state", "export_effective", "log_effective",
]


def __getattr__(name):
    """`_BASE` 由 read.load() 原地更新，动态透传 common 中的共享快照。"""
    if name == "_BASE":
        from . import common
        return common._BASE
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | {"_BASE"})
