"""系统运行参数：页面状态、生效值导出与启动日志。"""
from __future__ import annotations

import time

from . import common as C
from . import read as R


def state() -> dict:
    """给「系统设置 → 系统参数」页面的完整状态：分组、逐项生效值/默认值/是否被改过、最近变更。"""
    over = R._read_overrides()
    base = R.defaults()
    items = []
    for key, spec in C.SPEC.items():
        val = R._current(key)
        if spec["apply"] == "mcp" and key == "mcp_allowed_hosts":
            val = list(val or [])
            default = list(base.get(key) or [])
        else:
            default = base.get(key)
        if spec["type"] == "host_list" and not isinstance(val, list):
            val = [] if not val else [str(val)]
        items.append({
            "key": key,
            "group": spec["group"],
            "label": spec["label"],
            "desc": spec["desc"],
            "type": spec["type"],
            "env": spec["env"],
            "value": val,
            "default": default,
            "overridden": key in over,
            "min": spec["min"],
            "max": spec["max"],
            "step": spec["step"],
            "unit": spec["unit"],
            "security": spec["security"],
            "hot_apply": True,
        })
    by_group = []
    for g in C.GROUPS:
        rows = [it for it in items if it["group"] == g]
        if rows:
            by_group.append({"group": g, "items": rows})
    return {
        "scope": "global",
        "groups": by_group,
        "overrides": {k: (C._jsonable(v)) for k, v in over.items()},
        "history": C.history(10),
        "env_only": C.ENV_ONLY,
        "notes": [
            "本层为全局系统参数：管理员修改后立即生效，所有用户共用，不需要重启。",
            "优先级：单次请求参数 > 知识库级绑定 > 个人设置（系统设置页）> 系统参数（本页）> .env 默认值。",
            "修改安全类参数会改变安全边界，保存前会二次确认，并写入审计日志。",
            "左侧「环境与进程」类参数（JWT 密钥、数据库路径、端口等）不支持热改，需改 .env 后重启服务。",
        ],
    }


def _env_only_values() -> dict:
    """只读的环境变量类配置当前值（密钥脱敏）。"""
    import os

    from .. import config as cfg

    fallbacks = {
        "KB_DATA_DIR": str(cfg.DATA_DIR),
        "KB_UPLOAD_DIR": str(cfg.UPLOAD_DIR),
        "KB_DB_PATH": str(cfg.DB_PATH),
        "JWT_SECRET": getattr(C.settings, "jwt_secret", ""),
        "SERVER_PORT": getattr(C.settings, "server_port", ""),
        "KB_ENV_FILE": str(cfg.ENV_FILE),
        "MCP_PATH": getattr(C.settings, "mcp_path", "/mcp"),
    }
    out = {}
    for it in C.ENV_ONLY:
        env = it["env"]
        raw = os.environ.get(env)
        if raw is not None:
            source = "env"
        elif env in fallbacks:
            raw, source = str(fallbacks[env]), "settings"
        else:
            raw, source = "", "unset"
        val = C._mask(raw) if "SECRET" in env else raw
        out[env] = {"value": val, "source": source, "label": it["label"], "note": it["note"],
                    "restart": True}
    return out


def export_effective() -> dict:
    """导出一份当前「最终生效配置」，用于排障 / 提交问题（密钥已脱敏）。"""
    dumped = {}
    try:
        raw = C.settings.model_dump()
    except Exception:  # noqa: BLE001
        raw = {}
    for k, v in raw.items():
        dumped[k] = C._mask(v) if k in C._SECRET_FIELDS else C._jsonable(v)
    over = R._read_overrides()
    return {
        "exported_at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
        "layers": {
            "1_env_only": _env_only_values(),
            "2_sys_config": {"values": {k: C._jsonable(v) for k, v in R.effective().items()},
                             "overridden": sorted(over.keys())},
            "3_settings_singleton": dumped,
            "defaults_from_env": {k: C._jsonable(v) for k, v in R.defaults().items()},
        },
        "history_recent": C.history(5),
    }


def log_effective() -> None:
    """启动时打印一份最终生效的系统参数，替代人工逐个翻 .env（* = 管理员覆盖值）。"""
    over = R._read_overrides()
    parts = []
    for g in C.GROUPS:
        seg = []
        for key, spec in C.SPEC.items():
            if spec["group"] != g:
                continue
            val = R._current(key)
            if isinstance(val, list):
                val = ",".join(val) or "(空)"
            elif isinstance(val, bool):
                val = "on" if val else "off"
            seg.append(f"{key}={val}{'*' if key in over else ''}")
        if seg:
            parts.append(f"  {g}: " + " ".join(seg))
    print("[config] 系统参数生效值（* 为管理员在界面覆盖，未标注跟随 .env 默认）：")
    for line in parts:
        print(line)
    print("[config] 需重启才生效（仅 .env 可改）：" + "、".join(i["env"] for i in C.ENV_ONLY))
