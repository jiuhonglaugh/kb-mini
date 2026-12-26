"""用户设置写入：类型归整与 partial override 合并保存。"""
from __future__ import annotations

import json

from ..database import get_db
from .common import EDITABLE, _mask, _read_stored, _user_key
from .read import effective, get_all


def _coerce(k: str, typ, val):
    """按字段类型做类型归整；不合法抛 ValueError（路由层转 400）。"""
    if typ is bool:
        if isinstance(val, str):
            val = val.strip().lower() in ("1", "true", "yes", "on")
        return bool(val)
    if typ is int:
        if isinstance(val, bool):
            raise ValueError(f"字段 {k} 需要整数")
        return int(val)
    if typ is float:
        return float(val)
    if typ is list:
        if not isinstance(val, list):
            raise ValueError(f"字段 {k} 需要数组类型")
        return val
    return str(val)


def update(user_id: int, patch: dict) -> dict:
    """只保存用户**显式改过**的键（partial override），其余继续跟随系统默认值。

    之前的实现会把 EDITABLE 的全部字段整体写进 user_settings:{id}，等于把当时的所有默认值
    冻结成该用户的个人快照——之后运维在「系统参数」或 .env 里调整默认值，对点过保存的用户
    永久不生效，页面上还看不出来。现在只落显式改动的键，读取时按「系统默认 → 个人覆盖」逐键合并。
    """
    current = effective(user_id)
    stored = _read_stored(user_id)
    changed: dict = {}
    for k, typ in EDITABLE.items():
        if k not in patch:
            continue
        val = patch[k]
        # 空字符串 api_key / model 表示清空
        if val is None or val == "":
            if k in ("embedding_api_key", "qa_api_key", "embedding_model"):
                if current.get(k):
                    stored[k] = ""
                    changed[k] = ""
                continue
        # 前端把脱敏后的密钥原样回传（如 sk-***abc）：视为「未修改」，不覆盖真实密钥
        if k in ("embedding_api_key", "qa_api_key") and isinstance(val, str) and "*" in val:
            if val == _mask(str(current.get(k, "") or "")):
                continue
        try:
            coerced = _coerce(k, typ, val)
        except (ValueError, TypeError):
            raise ValueError(f"字段 {k} 的值格式不正确")
        # 与当前生效值相同、且本来就没有个人覆盖：不新增覆盖（继续跟随系统默认）
        if k not in stored and coerced == current.get(k):
            continue
        stored[k] = coerced
        changed[k] = coerced

    if changed:
        with get_db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
                (_user_key(user_id), json.dumps(stored, ensure_ascii=False)),
            )
        # 清空 embedding 探测缓存，让该用户的新配置下次生效
        from .. import embedding
        embedding.reset_info()

    return get_all(user_id)
