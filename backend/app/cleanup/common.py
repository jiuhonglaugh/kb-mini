"""数据自动清理公共层：配置读写、目标元信息、文件枚举与格式化。"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import BASE_DIR, DATA_DIR, settings
from ..database import get_db

CONFIG_KEY = "system_cleanup"

DEFAULT_CONFIG = {
    "enabled": True,
    "retention_days": 7,
    "run_time": "03:00",
    "targets": {
        "audit_logs": True,
        "qa_history": True,
        "retrieval_tests": True,
        "db_backups": True,
        "log_files": True,
    },
    "last_run": "",       # 上次执行时间（实际执行完成时写）
    "last_result": "",    # 上次执行结果摘要
}

# 可清理项元信息（前端展示用）
DB_TARGETS = {
    "audit_logs": ("审计日志", "audit_logs", "登录/检索/问答/越权等操作留痕"),
    "qa_history": ("问答历史", "qa_history", "用户问答记录与引用来源"),
    "retrieval_tests": ("检索测试记录", "retrieval_tests", "检索测试与 Lab 调试的历史结果"),
}
FILE_TARGETS = {
    "db_backups": ("数据库备份文件", "backup", "data 目录下的 kb.sqlite3.bak-* 历史备份"),
    "log_files": ("运行日志文件", "log", "backend 目录下的 *.log 运行日志"),
}
ALL_TARGETS = {**{k: v[0] for k, v in DB_TARGETS.items()}, **{k: v[0] for k, v in FILE_TARGETS.items()}}


def get_config() -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_meta WHERE key=?", (CONFIG_KEY,)).fetchone()
    cfg = json.loads(row["value"]) if row and row["value"] else {}
    merged = dict(DEFAULT_CONFIG)
    merged["targets"] = dict(DEFAULT_CONFIG["targets"])
    if isinstance(cfg, dict):
        for k in ("enabled", "retention_days", "run_time", "last_run", "last_result"):
            if k in cfg:
                merged[k] = cfg[k]
        if isinstance(cfg.get("targets"), dict):
            for k, v in cfg["targets"].items():
                if k in merged["targets"]:
                    merged["targets"][k] = bool(v)
    return merged


def save_config(patch: dict) -> dict:
    cfg = get_config()
    if "enabled" in patch:
        cfg["enabled"] = bool(patch["enabled"])
    if "retention_days" in patch:
        days = int(patch["retention_days"])
        if days < 1 or days > 3650:
            raise ValueError("保留天数需在 1 ~ 3650 之间")
        cfg["retention_days"] = days
    if "run_time" in patch:
        rt = str(patch["run_time"]).strip()
        try:
            hh, mm = rt.split(":")
            if not (0 <= int(hh) <= 23 and 0 <= int(mm) <= 59):
                raise ValueError
        except Exception:
            raise ValueError("执行时间格式应为 HH:MM（24 小时制）")
        cfg["run_time"] = f"{int(hh):02d}:{int(mm):02d}"
    if isinstance(patch.get("targets"), dict):
        for k, v in patch["targets"].items():
            if k in cfg["targets"]:
                cfg["targets"][k] = bool(v)
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (CONFIG_KEY, json.dumps(cfg, ensure_ascii=False)),
        )
    return cfg


def _set_last_run(at: str, result: str) -> None:
    cfg = get_config()
    cfg["last_run"] = at
    cfg["last_result"] = result
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (CONFIG_KEY, json.dumps(cfg, ensure_ascii=False)),
        )


# ---------------- 文件枚举 ----------------
def _backup_files() -> list[Path]:
    try:
        return sorted(p for p in DATA_DIR.glob("kb.sqlite3.bak-*") if p.is_file())
    except Exception:
        return []


def _log_files() -> list[Path]:
    try:
        return sorted(p for p in BASE_DIR.glob("*.log") if p.is_file())
    except Exception:
        return []


def _upload_stats() -> dict:
    """上传目录占用（仅展示，不清理）：文件数 / 总字节。"""
    up = DATA_DIR / "uploads"
    count = 0
    size = 0
    if up.is_dir():
        try:
            for p in up.rglob("*"):
                if p.is_file():
                    count += 1
                    try:
                        size += p.stat().st_size
                    except OSError:
                        pass
        except Exception:
            pass
    return {"files": count, "bytes": size}


def _human(n: int) -> str:
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"
