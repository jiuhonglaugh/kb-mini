"""备份配置读写：默认模板初始化、内存校验后落盘与远程目标单项维护。"""
from __future__ import annotations

import json

from .common import CONFIG_PATH, EXAMPLE_PATH, Config


def get_config() -> dict:
    if not CONFIG_PATH.exists():
        # 首次运行：从模板在目标位置生成一份默认配置（如持久化目录），
        # 之后网页上的改动都会写回这里，无需预先手工放置文件。
        template = EXAMPLE_PATH.read_text(encoding="utf-8")
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(template, encoding="utf-8")
        except OSError:
            pass  # 目标不可写时退化为内存态，页面仍可用（保存会报错提示）
        raw = json.loads(template)
    else:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    # 兼容旧配置：给没有任务级字段的目标补默认值，保证前端拿到完整结构
    for r in raw.get("remotes", []):
        src = r.get("sources")
        if not src:
            r["sources"] = {"database": True, "uploads": True}
        else:
            # 旧字段 sqlite/postgres/files → 新的 database/uploads
            r["sources"].setdefault("database", bool(src.get("sqlite", False)) or bool(src.get("postgres", False)))
            r["sources"].setdefault("uploads", bool(src.get("files", True)))
        r.setdefault("schedule", {"mode": "once", "time": "03:00", "interval_minutes": 0, "run_on_start": False})
    return raw


def save_config(payload: dict) -> dict:
    # 去掉前端可能附加的 _说明 字段
    safe = {k: v for k, v in payload.items() if not k.startswith("_")}
    # 先在内存里校验，通过后才落盘：无需"写→读→回滚"，配置永远不会被写坏
    cfg = Config.from_dict(safe, CONFIG_PATH)
    errs = cfg.validate()
    if errs:
        raise ValueError("；".join(errs))
    CONFIG_PATH.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True}


def save_remote(index: int, remote: dict) -> dict:
    """单独保存一个远程目标：只替换/追加 remotes[index]，不影响其它目标。"""
    cfg = get_config()
    remotes = cfg.get("remotes", [])
    remote = {k: v for k, v in remote.items() if not k.startswith("_")}
    if 0 <= index < len(remotes):
        remotes[index] = remote
    else:
        remotes.append(remote)
    cfg["remotes"] = remotes
    return save_config(cfg)


def delete_remote(index: int) -> dict:
    """单独删除一个远程目标。"""
    cfg = get_config()
    remotes = cfg.get("remotes", [])
    if 0 <= index < len(remotes):
        remotes.pop(index)
    cfg["remotes"] = remotes
    return save_config(cfg)
