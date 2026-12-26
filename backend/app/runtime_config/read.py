"""系统运行参数：读取、环境默认值快照与热生效。"""
from __future__ import annotations

from . import common as C
from .validate import _validate


def _read_overrides() -> dict:
    """库里已覆盖的 SPEC 键（忽略已下线的未知键）。"""
    raw = C.sys_config._read()
    out = {}
    for k in C.SPEC:
        if k in raw:
            try:
                out[k] = _validate(k, raw[k])
            except ValueError:
                continue  # 脏数据按未覆盖处理，避免整页打不开
    return out


def _env_default(key: str):
    """从 settings 单例当前值推出该项的环境变量默认值。"""
    if key == "mcp_allowed_hosts":
        from .. import mcp_server
        try:
            return list(mcp_server.normalize_extra_hosts(getattr(C.settings, "mcp_allowed_hosts", "")))
        except ValueError:
            return []
    v = getattr(C.settings, key, None)
    if C.SPEC[key]["type"] == "bool":
        return bool(v)
    if C.SPEC[key]["type"] == "int":
        return int(v)
    if C.SPEC[key]["type"] == "float":
        return float(v)
    return v


def _current(key: str):
    """该键当前真正生效的值。"""
    spec = C.SPEC[key]
    if spec["apply"] == "mcp":
        from .. import mcp_server
        if key == "mcp_allowed_hosts":
            return list(mcp_server.extra_hosts())
        return bool(mcp_server.dns_rebinding_disabled())
    base = C._BASE[key] if C._BASE is not None else None
    over = _read_overrides()
    if key in over:
        return over[key]
    return base if base is not None else _env_default(key)


def load() -> dict:
    """启动时调用：抓一份环境变量默认值快照，再把库里已保存的系统参数热写入 settings 单例。"""
    C._BASE = {k: _env_default(k) for k in C.SPEC}
    _apply(_read_overrides())
    return effective()


def _apply(overrides: dict) -> None:
    """把「库里的覆盖值 + 环境默认值」写回 settings 单例（原地改，所有模块共享同一对象）。"""
    if C._BASE is None:
        return
    for key, spec in C.SPEC.items():
        if spec["apply"] == "mcp":
            continue  # MCP 两项由 mcp_server 直接读 sys_config，不写进 settings
        val = overrides[key] if key in overrides else C._BASE[key]
        object.__setattr__(C.settings, key, val)


def defaults() -> dict:
    if C._BASE is None:
        load()
    return dict(C._BASE)


def overridden_keys() -> set[str]:
    """哪些键被管理员用系统参数覆盖了（供「参数来源」区分 系统参数 vs 环境默认）。"""
    return set(_read_overrides().keys())


def effective() -> dict:
    return {k: _current(k) for k in C.SPEC}
