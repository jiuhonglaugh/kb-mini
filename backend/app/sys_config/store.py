"""系统级运行时配置：持久化在 app_meta(key='sys_config')，管理员改后即时生效。"""
from __future__ import annotations

import json

from ..database import get_db

KEY = "sys_config"


def _read() -> dict:
    """读取全部系统级覆盖项；表/库还没就绪时返回空字典（启动早期也能安全调用）。"""
    try:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM app_meta WHERE key=?", (KEY,)).fetchone()
    except Exception:  # noqa: BLE001 - 首次启动、迁移前等场景按「未配置」处理
        return {}
    if row is None:
        return {}
    try:
        data = json.loads(row["value"])
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def has(key: str) -> bool:
    return key in _read()


def get(key: str, default=None):
    return _read().get(key, default)


def update(patch: dict) -> dict:
    """浅合并写入若干键，返回写入后的完整存储。"""
    data = _read()
    for k, v in (patch or {}).items():
        data[str(k)] = v
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (KEY, json.dumps(data, ensure_ascii=False)),
        )
    return data


def replace(data: dict) -> dict:
    """整体替换存储内容（回滚 / 恢复默认时用；调用方负责保留不属于自己的键）。"""
    payload = dict(data or {})
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (KEY, json.dumps(payload, ensure_ascii=False)),
        )
    return payload
