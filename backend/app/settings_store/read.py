"""用户设置读取：生效配置合并、密钥脱敏与历史全局配置兼容。"""
from __future__ import annotations

import json

from ..config import settings
from ..database import get_db
from .common import EDITABLE, LEGACY_KEY, _defaults, _mask, _read_stored


def get_all(user_id: int, raw_secrets: bool = False) -> dict:
    """返回该用户生效的设置。api_key 默认脱敏。"""
    data = _defaults()
    for k in EDITABLE:
        # 兼容：全局 settings 已由 load_saved_settings 加载旧配置
        pass
    stored = _read_stored(user_id)
    for k in EDITABLE:
        if k in stored:
            data[k] = stored[k]
    if not raw_secrets:
        for k in ("embedding_api_key", "qa_api_key"):
            v = str(data.get(k, ""))
            data[k] = _mask(v)
            data[k + "_set"] = bool(v)
    return data


def effective(user_id: int) -> dict:
    """执行层用：返回该用户生效的原始配置（含真实密钥）。"""
    return get_all(user_id, raw_secrets=True)


def load_saved_settings() -> None:
    """启动时把旧的全局配置热更新到 settings 实例，作为所有用户的默认值基础。

    新架构下用户配置按 user_id 存储；这里仅为兼容历史全局配置与新用户默认值。
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key=?", (LEGACY_KEY,)
        ).fetchone()
    if not row:
        return
    try:
        stored = json.loads(row["value"])
    except Exception:  # noqa: BLE001
        return
    for k, typ in EDITABLE.items():
        if k not in stored:
            continue
        val = stored[k]
        try:
            if typ is bool:
                val = bool(val)
            elif typ is int:
                val = int(val)
            elif typ is float:
                val = float(val)
            elif typ is list:
                if not isinstance(val, list):
                    continue
            else:
                val = str(val)
            object.__setattr__(settings, k, val)
        except (ValueError, TypeError):
            continue
