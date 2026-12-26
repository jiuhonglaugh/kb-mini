"""系统级运行时配置：持久化在 app_meta(key='sys_config')，管理员改后即时生效、无需重启。

分层约定（与「个人设置」区分）：
- 环境变量 / .env 只是**默认值**：库里没有该键时回落到 settings 的当前值；
- 管理员在页面上改过的键才写库（部分覆盖），没改过的键继续跟随默认值；
- 消费方每次用 get(key, default) 取最新值，**不要在 import 时缓存**，才能热生效。

当前使用方：mcp_server（MCP 主机白名单 / DNS rebinding 保护开关）。
"""
from __future__ import annotations

import json

from ..database import get_db
from .store import KEY, _read, get, has, replace, update

__all__ = [
    "KEY",
    "_read",
    "get",
    "has",
    "replace",
    "update",
    "json",
    "get_db",
]
