"""系统运行参数：类型规整与范围校验。"""
from __future__ import annotations

from . import common as C


def _validate(key: str, raw):
    """把入参规整成该键的类型并做范围校验；不合法抛 ValueError（路由层转 400）。"""
    spec = C.SPEC[key]
    typ = spec["type"]
    if typ == "bool":
        if isinstance(raw, str):
            low = raw.strip().lower()
            if low in ("1", "true", "yes", "on"):
                return True
            if low in ("0", "false", "no", "off", ""):
                return False
            raise ValueError(f"「{spec['label']}」需要开关值（true / false）")
        return bool(raw)
    if typ == "int":
        if isinstance(raw, bool):
            raise ValueError(f"「{spec['label']}」需要整数")
        try:
            n = int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"「{spec['label']}」需要整数")
        if isinstance(raw, float) and not float(raw).is_integer():
            raise ValueError(f"「{spec['label']}」需要整数")
        _check_range(spec, n)
        return n
    if typ == "float":
        try:
            f = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"「{spec['label']}」需要数字")
        if f != f:  # NaN
            raise ValueError(f"「{spec['label']}」需要数字")
        _check_range(spec, f)
        return round(f, 6)
    if typ == "host_list":
        from .. import mcp_server
        try:
            return mcp_server.normalize_extra_hosts(raw)  # str（逗号分隔）或 list 都接受
        except ValueError as e:
            raise ValueError(f"「{spec['label']}」不合法：{e}")
    # str
    s = str(raw if raw is not None else "").strip()
    if len(s) > 300:
        raise ValueError(f"「{spec['label']}」太长（最多 300 字符）")
    return s


def _check_range(spec: dict, v) -> None:
    lo, hi = spec.get("min"), spec.get("max")
    if lo is not None and v < lo:
        raise ValueError(f"「{spec['label']}」不能小于 {lo}")
    if hi is not None and v > hi:
        raise ValueError(f"「{spec['label']}」不能大于 {hi}")
