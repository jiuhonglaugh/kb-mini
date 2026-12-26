"""自定义解析沙箱全局配置的读写与校验。"""
from __future__ import annotations

import json

from ..database import get_db
from .constants import (
    BLOCKED_OPS_CATALOG,
    DEFAULT_ALLOWED,
    DEFAULT_BLOCKED,
    DEFAULT_BLOCKED_CALLS,
    DEFAULT_BLOCKED_IMPORTS,
    DEFAULT_CONFIG,
    KEY,
    PACKAGE_CATALOG,
    BLOCKED_IMPORT_SUGGESTIONS,
    BLOCKED_CALL_SUGGESTIONS,
)


def _clean_names(val) -> list[str]:
    """把任意输入清洗成去空白、去重、仅合法标识/点号路径的字符串列表。"""
    out: list[str] = []
    if not isinstance(val, list):
        return out
    for x in val:
        s = str(x).strip()
        if not s or s in out:
            continue
        # 只允许 字母/数字/下划线/点，且以字母或下划线开头
        parts = s.split(".")
        if all(p and (p[0].isalpha() or p[0] == "_") and all(c.isalnum() or c == "_" for c in p) for p in parts):
            out.append(s)
    return out


def get() -> dict:
    """返回生效配置：默认值 + 已保存项覆盖。"""
    cfg = dict(DEFAULT_CONFIG)
    cfg["allowed_packages"] = list(DEFAULT_ALLOWED)
    cfg["blocked_ops"] = list(DEFAULT_BLOCKED)
    cfg["blocked_imports"] = list(DEFAULT_BLOCKED_IMPORTS)
    cfg["blocked_calls"] = list(DEFAULT_BLOCKED_CALLS)
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_meta WHERE key=?", (KEY,)).fetchone()
    if row:
        try:
            stored = json.loads(row["value"])
            if isinstance(stored, dict):
                if isinstance(stored.get("allowed_packages"), list):
                    cfg["allowed_packages"] = [str(x) for x in stored["allowed_packages"]]
                if isinstance(stored.get("blocked_ops"), list):
                    cfg["blocked_ops"] = [str(x) for x in stored["blocked_ops"]]
                if isinstance(stored.get("blocked_imports"), list):
                    cfg["blocked_imports"] = [str(x) for x in stored["blocked_imports"]]
                if isinstance(stored.get("blocked_calls"), list):
                    cfg["blocked_calls"] = [str(x) for x in stored["blocked_calls"]]
                for k in ("timeout_sec", "max_output_chars"):
                    if k in stored:
                        try:
                            cfg[k] = int(stored[k])
                        except (ValueError, TypeError):
                            pass
        except Exception:  # noqa: BLE001
            pass
    cfg["timeout_sec"] = max(1, min(120, int(cfg["timeout_sec"])))
    cfg["max_output_chars"] = max(1000, min(2000000, int(cfg["max_output_chars"])))
    return cfg


def save(patch: dict) -> dict:
    """校验并保存配置，返回生效配置。"""
    cfg = get()
    if "allowed_packages" in patch:
        val = patch["allowed_packages"]
        if not isinstance(val, list):
            raise ValueError("allowed_packages 必须是数组")
        # 顶层包名：去空白、去重、只允许合法标识
        names = []
        for x in val:
            s = str(x).strip()
            if s and s not in names:
                names.append(s)
        cfg["allowed_packages"] = names
    if "blocked_ops" in patch:
        val = patch["blocked_ops"]
        if not isinstance(val, list):
            raise ValueError("blocked_ops 必须是数组")
        known = {o["id"] for o in BLOCKED_OPS_CATALOG}
        cfg["blocked_ops"] = [str(x) for x in val if str(x) in known]
    if "blocked_imports" in patch:
        cfg["blocked_imports"] = _clean_names(patch["blocked_imports"])
    if "blocked_calls" in patch:
        cfg["blocked_calls"] = _clean_names(patch["blocked_calls"])
    for k in ("timeout_sec", "max_output_chars"):
        if k in patch:
            try:
                cfg[k] = int(patch[k])
            except (ValueError, TypeError):
                raise ValueError(f"{k} 必须是整数")
    cfg["timeout_sec"] = max(1, min(120, cfg["timeout_sec"]))
    cfg["max_output_chars"] = max(1000, min(2000000, cfg["max_output_chars"]))

    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (KEY, json.dumps({
                "allowed_packages": cfg["allowed_packages"],
                "blocked_ops": cfg["blocked_ops"],
                "blocked_imports": cfg["blocked_imports"],
                "blocked_calls": cfg["blocked_calls"],
                "timeout_sec": cfg["timeout_sec"],
                "max_output_chars": cfg["max_output_chars"],
            }, ensure_ascii=False)),
        )
    return cfg


def public() -> dict:
    """设置页用：配置 + 可选目录。"""
    return {
        "scope": "global",  # 作用域标记：全局配置，所有用户共用，仅管理员可改
        "config": get(),
        "catalog": {
            "packages": PACKAGE_CATALOG,
            "blocked_ops": BLOCKED_OPS_CATALOG,
            "blocked_import_suggestions": BLOCKED_IMPORT_SUGGESTIONS,
            "blocked_call_suggestions": BLOCKED_CALL_SUGGESTIONS,
        },
    }
