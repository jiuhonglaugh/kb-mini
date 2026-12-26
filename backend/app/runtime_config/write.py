"""系统运行参数：更新、恢复默认、回滚与热生效联动。"""
from __future__ import annotations

import time
import uuid

from . import common as C
from . import read as R
from .display import state
from .validate import _validate


def _fire_hooks(keys) -> None:
    """热生效后的联动：MCP 白名单要回写 SDK 传输安全对象；嵌入参数改了要清探测缓存。"""
    keys = set(keys)
    if keys & set(C._MCP_KEYS):
        try:
            from .. import mcp_server
            mcp_server.refresh_security()
        except Exception as e:  # noqa: BLE001 - 热刷新失败不阻断保存（重启后仍会生效）
            print(f"[sys_config][WARN] 刷新 MCP 传输安全失败：{e}")
    if any(k.startswith("embedding_") for k in keys):
        try:
            from .. import embedding
            embedding.reset_info()
        except Exception as e:  # noqa: BLE001
            print(f"[sys_config][WARN] 清嵌入探测缓存失败：{e}")


def _apply_and_record(new_over: dict, user_id: int | None, action: str) -> dict:
    """统一收口：写库（只保留 SPEC 键）→ 热生效 → 记历史 → 触发联动。返回本次变化。"""
    cur_over = R._read_overrides()
    changes = {}
    for k in C.SPEC:
        before = R._current(k)
        after = new_over[k] if k in new_over else R.defaults()[k]
        if before != after:
            changes[k] = {"before": before, "after": after}
    if not changes:
        return {"changed": {}, "state": state()}

    raw = C.sys_config._read()
    merged = {k: v for k, v in raw.items() if k not in C.SPEC}
    merged.update({k: v for k, v in new_over.items() if k in C.SPEC})
    C.sys_config.replace(merged)

    R._apply(new_over)
    entry = {
        "id": uuid.uuid4().hex[:8],
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
        "by": int(user_id or 0),
        "action": action,
        "changes": {k: {"before": C._jsonable(v["before"]), "after": C._jsonable(v["after"])}
                    for k, v in changes.items()},
        "overrides_before": {k: C._jsonable(v) for k, v in cur_over.items()},
        "overrides_after": {k: C._jsonable(v) for k, v in new_over.items()},
    }
    C._push_history(entry)
    _fire_hooks(changes.keys())
    return {"changed": changes, "entry": entry, "state": state()}


def update(patch: dict, user_id: int | None = None) -> dict:
    """保存若干系统参数（仅管理员接口调用）：校验 → 落库 → 立即生效 → 记历史。"""
    if not isinstance(patch, dict) or not patch:
        raise ValueError("没有可保存的修改")
    unknown = [k for k in patch if k not in C.SPEC]
    if unknown:
        raise ValueError(f"不支持的系统参数：{', '.join(unknown)}")
    cur_over = R._read_overrides()
    new_over = dict(cur_over)
    for k, raw in patch.items():
        val = _validate(k, raw)
        if val == R._current(k) and k not in cur_over:
            continue  # 与当前生效值相同且本来就没覆盖：不新增覆盖（继续跟随默认值）
        new_over[k] = val
    # 若某项被「改回默认值」，直接去掉覆盖，让后续 .env 调整继续对它生效
    for k in list(new_over.keys()):
        if k not in patch:
            continue
        if new_over[k] == R.defaults()[k]:
            new_over.pop(k, None)
    return _apply_and_record(new_over, user_id, "update")


def reset(keys: list[str], user_id: int | None = None) -> dict:
    """把若干项恢复为环境变量默认值（删除库里的覆盖）。"""
    if not isinstance(keys, list) or not keys:
        raise ValueError("请指定要恢复的项")
    cur_over = R._read_overrides()
    new_over = {k: v for k, v in cur_over.items() if k not in set(keys)}
    return _apply_and_record(new_over, user_id, "reset")


def rollback(entry_id: str, user_id: int | None = None) -> dict:
    """回滚到某条历史记录之前的状态（overrides_before 全量快照）。"""
    ent = next((e for e in C._history_raw() if e.get("id") == entry_id), None)
    if ent is None:
        raise ValueError("找不到该变更记录，可能已被历史清理")
    target = {k: v for k, v in (ent.get("overrides_before") or {}).items() if k in C.SPEC}
    return _apply_and_record(target, user_id, f"rollback:{entry_id}")
