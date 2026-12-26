"""命令行入口：备份 / 恢复 / 列举 / 测试远程 / 校验配置 / 定时守护。

用法（在 kb-app 目录）：
    python -m backup.cli validate
    python -m backup.cli run
    python -m backup.cli list
    python -m backup.cli restore --run <id> --sqlite-target <path>
    python -m backup.cli test-remote --name <name>
    python -m backup.cli schedule
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime

from .config import Config
from . import core


def _load(path: str | None) -> Config:
    cfg = Config.load(path)
    errs = cfg.validate()
    if errs:
        print("配置校验失败：", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        sys.exit(2)
    return cfg


def cmd_validate(args) -> None:
    cfg = Config.load(args.config)
    errs = cfg.validate()
    if errs:
        print("✗ 配置有问题：")
        for e in errs:
            print("  - " + e)
        sys.exit(2)
    print("✓ 配置校验通过")
    print(f"  备份根目录: {cfg.backup_root}")
    print(f"  数据库: sqlite={'开' if cfg.sqlite.enabled else '关'} postgres={'开' if cfg.postgres.enabled else '关'}")
    print(f"  文件备份: {'开' if cfg.files.enabled else '关'}（{len(cfg.files.dirs)} 个目录）")
    print(f"  远程目标: {len([r for r in cfg.remotes if r.enabled])} 个已启用")
    for r in cfg.remotes:
        if r.schedule.mode == "daily":
            sched = f"每天 {r.schedule.time}"
        elif r.schedule.mode == "interval":
            sched = f"每 {r.schedule.interval_minutes} 分钟"
        else:
            sched = "仅手动"
        print(f"  任务[{r.name}] 定时: {sched}")


def cmd_run(args) -> None:
    cfg = _load(args.config)
    def progress(msg: str):
        print(f"  · {msg}")
    run = core.create_backup(cfg, progress, task_name=getattr(args, "task_name", "") or "")
    out = run.manifest()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if run.status == "failed":
        sys.exit(1)


def cmd_run_task(args) -> None:
    """只执行一个备份目标：按全局配置备份当前数据库+文件目录，上传到它自己的目标。"""
    cfg = _load(args.config)
    idx = int(args.index)
    if idx < 0 or idx >= len(cfg.remotes):
        print(json.dumps({"error": f"目标索引不存在: {idx}"}, ensure_ascii=False))
        sys.exit(2)
    rcfg = cfg.remotes[idx]
    # 目标处于禁用状态时，create_backup 会跳过上传，manifest 无 targets，
    # 前端列表会误显示成"本地目录 + 成功"。这里直接拒绝，避免误导。
    if not rcfg.enabled:
        print(json.dumps({
            "error": f"备份目标「{rcfg.name}」已禁用，请先在任务列表打开它的启用开关后再执行",
            "status": "failed",
        }, ensure_ascii=False))
        sys.exit(3)
    def progress(msg: str):
        print(f"  · {msg}")
    run = core.create_backup(
        cfg, progress, task_name=f"立即备份-{rcfg.name}", trigger="manual",
        sources=rcfg.sources, only_remote_index=idx,
    )
    out = run.manifest()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if run.status == "failed":
        sys.exit(1)


def cmd_list(args) -> None:
    cfg = _load(args.config)
    runs = core.list_runs(cfg)
    print(json.dumps(runs, ensure_ascii=False, indent=2))


def cmd_records(args) -> None:
    cfg = _load(args.config)
    print(json.dumps(core.list_records(cfg), ensure_ascii=False, indent=2))


def _parse_ids(raw) -> list[int] | None:
    out = []
    for x in (raw or "").split(","):
        x = x.strip()
        if x:
            try:
                out.append(int(x))
            except ValueError:
                pass
    return out or None


def _parse_paths(raw) -> list[str] | None:
    # 用 '|' 分隔路径（文件名里几乎不会出现），避免与路径中的空格/逗号冲突
    out = [p.strip() for p in (raw or "").split("|") if p.strip()]
    return out or None


def cmd_restore(args) -> None:
    cfg = _load(args.config)
    result = core.restore(
        cfg, args.run,
        restore_sqlite_db=args.sqlite,
        sqlite_target=args.sqlite_target,
        postgres_clean=args.pg_clean,
        restore_files=getattr(args, "restore_files", False),
        files_to=args.files_to,
        source_remote=getattr(args, "source_remote", "") or "",
        tables=[t.strip() for t in (getattr(args, "tables", "") or "").split(",") if t.strip()] or None,
        kb_ids=_parse_ids(getattr(args, "kb_ids", "")),
        doc_ids=_parse_ids(getattr(args, "doc_ids", "")),
        file_paths=_parse_paths(getattr(args, "file_paths", "")),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_test_remote(args) -> None:
    cfg = _load(args.config)
    info = core.test_remote(cfg, args.name, upload_probe=args.probe)
    print(json.dumps(info, ensure_ascii=False, indent=2))


# 守护每 30 秒检查一次，避免错过分钟边界
_SCHED_TICK = 30


def _load_sched_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_sched_state(path: Path, state: dict) -> None:
    try:
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _task_due(sch, last_iso: str | None, now: datetime) -> bool:
    """判断某个任务此刻是否到点。"""
    if sch.mode == "once":
        return False
    if sch.mode == "daily":
        if now.strftime("%H:%M") != sch.time:
            return False
        # 同一天只跑一次
        if last_iso:
            try:
                last = datetime.fromisoformat(last_iso)
                if last.date() == now.date():
                    return False
            except Exception:
                pass
        return True
    if sch.mode == "interval":
        if sch.interval_minutes <= 0:
            return False
        if not last_iso:
            return True
        try:
            last = datetime.fromisoformat(last_iso)
            return (now - last).total_seconds() >= sch.interval_minutes * 60
        except Exception:
            return True
    return False


def cmd_schedule(args) -> None:
    cfg = _load(args.config)
    state_path = cfg.backup_root.parent / "scheduler_state.json"
    state = _load_sched_state(state_path)
    scheduled = [(i, r) for i, r in enumerate(cfg.remotes)
                 if r.enabled and r.schedule.mode != "once"]
    print(f"定时守护启动：{len(scheduled)} 个任务启用定时，每 {_SCHED_TICK}s 检查一次，Ctrl+C 退出", flush=True)
    if not scheduled:
        print("没有启用定时的备份目标，守护保持待命（可在备份配置里为任务设置定时）。", flush=True)

    # 守护启动时立即跑一次的任务
    for i, r in enumerate(cfg.remotes):
        if r.enabled and r.schedule.run_on_start:
            try:
                core.create_backup(cfg, lambda m: print(f"  · {m}", flush=True),
                                   task_name=f"启动备份-{r.name}", trigger="startup",
                                   sources=r.sources, only_remote_index=i)
            except Exception as e:
                print(f"启动备份[{r.name}]失败: {e}", flush=True)

    while True:
        time.sleep(_SCHED_TICK)
        now = datetime.now()
        # 配置可能在运行期被修改，定期重载
        try:
            cfg = _load(args.config)
        except Exception as e:
            print(f"重载配置失败，沿用旧配置: {e}", flush=True)
        for i, r in enumerate(cfg.remotes):
            if not r.enabled or r.schedule.mode == "once":
                continue
            key = r.name
            if not _task_due(r.schedule, state.get(key), now):
                continue
            state[key] = now.isoformat(timespec="seconds")
            _save_sched_state(state_path, state)
            print(f"任务[{r.name}]到点，开始备份（{r.schedule.mode}）…", flush=True)
            try:
                run = core.create_backup(
                    cfg, lambda m: print(f"  · {m}", flush=True),
                    task_name=f"定时备份-{r.name}", trigger="schedule",
                    sources=r.sources, only_remote_index=i,
                )
                print(f"任务[{r.name}]备份完成: {run.run_id} ({run.status})", flush=True)
            except Exception as e:
                print(f"任务[{r.name}]备份失败: {e}", flush=True)


def main() -> None:
    p = argparse.ArgumentParser(prog="backup", description="KB Mini 备份与恢复工具")
    p.add_argument("--config", help="配置文件路径（默认 backup/config.json）")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("validate", help="校验配置").set_defaults(func=cmd_validate)
    pr_run = sub.add_parser("run", help="立即备份（全部目标）")
    pr_run.add_argument("--task-name", default="", help="任务名称（默认：手动备份）")
    pr_run.set_defaults(func=cmd_run)
    pr_task = sub.add_parser("run-task", help="只备份单个目标")
    pr_task.add_argument("--index", required=True, type=int, help="目标索引（remotes 数组下标）")
    pr_task.set_defaults(func=cmd_run_task)
    sub.add_parser("list", help="列举本地备份").set_defaults(func=cmd_list)
    sub.add_parser("records", help="列举全部备份记录（本地+远程）").set_defaults(func=cmd_records)

    pr = sub.add_parser("restore", help="恢复备份")
    pr.add_argument("--run", required=True, help="run_id")
    pr.add_argument("--sqlite", action="store_true", help="恢复 SQLite 库")
    pr.add_argument("--sqlite-target", default="", help="SQLite 目标路径（默认配置里的 source）")
    pr.add_argument("--pg-clean", action="store_true", help="pg_restore 前先清空")
    pr.add_argument("--restore-files", action="store_true", help="恢复上传文件到配置的固定目录")
    pr.add_argument("--tables", default="", help="按表恢复 SQLite，逗号分隔表名；留空=整库覆盖")
    pr.add_argument("--kb-ids", default="", help="按知识库范围恢复，逗号分隔 id（连带其下文档/切片）")
    pr.add_argument("--doc-ids", default="", help="按文档范围恢复，逗号分隔 id（连带其所属知识库/切片）")
    pr.add_argument("--file-paths", default="", help="只恢复指定文件/目录，'|' 分隔路径；留空=全部文件")
    pr.add_argument("--files-to", default="", help="文件解包目标目录（兼容用，一般无需指定）")
    pr.add_argument("--source-remote", default="", help="从指定远程目标拉回产物再恢复（本地产物丢失时用）")
    pr.set_defaults(func=cmd_restore)

    pt = sub.add_parser("test-remote", help="测试远程连通")
    pt.add_argument("--name", required=True, help="远程配置 name")
    pt.add_argument("--probe", action="store_true", help="附带上传探针文件")
    pt.set_defaults(func=cmd_test_remote)

    sub.add_parser("schedule", help="定时守护进程").set_defaults(func=cmd_schedule)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
