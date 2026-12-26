"""PostgreSQL 逻辑备份（pg_dump / pg_restore）。

用子进程调用 pg_dump，密码经 stdin/环境变量传递，不落命令行历史。
支持 custom（默认，可单表恢复）与 plain（SQL 文本）两种格式。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..config import DatabaseCfg
from ..models import Artifact

WIN = os.name == "nt"


def _dump_cmd(cfg: DatabaseCfg, out_file: Path) -> list[str]:
    cmd = [cfg.pg_dump_path, "-h", cfg.host, "-p", str(cfg.port),
           "-U", cfg.user, "-d", cfg.database]
    if cfg.fmt == "plain":
        cmd.append("-Fp")
        cmd += ["-f", str(out_file)]
    else:
        cmd += ["-Fc", "-f", str(out_file)]
    return cmd


def backup_postgres(cfg: DatabaseCfg, dest: Path, run_id: str) -> Artifact:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ext = "sql" if cfg.fmt == "plain" else "dump"
    out = dest / f"{run_id}-pg_{cfg.database}.{ext}"

    env = os.environ.copy()
    env["PGPASSWORD"] = cfg.password
    cmd = _dump_cmd(cfg, out)
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"pg_dump 失败: {proc.stderr.strip() or proc.stdout.strip()}")
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("pg_dump 产出为空")

    art = Artifact(kind="postgres", filename=out.name, path=out)
    art.finish()
    return art


def restore_postgres(cfg: DatabaseCfg, backup_file: Path, clean: bool = False) -> None:
    """用 pg_restore 恢复到目标库。custom 格式用 pg_restore，plain 用 psql。"""
    if not backup_file.exists():
        raise FileNotFoundError(f"备份文件不存在: {backup_file}")
    env = os.environ.copy()
    env["PGPASSWORD"] = cfg.password
    if cfg.fmt == "plain":
        cmd = ["psql", "-h", cfg.host, "-p", str(cfg.port), "-U", cfg.user,
               "-d", cfg.database, "-f", str(backup_file)]
    else:
        cmd = [cfg.pg_restore_path, "-h", cfg.host, "-p", str(cfg.port),
               "-U", cfg.user, "-d", cfg.database]
        if clean:
            cmd.append("--clean")
        cmd.append(str(backup_file))
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"pg_restore 失败: {proc.stderr.strip() or proc.stdout.strip()}")
