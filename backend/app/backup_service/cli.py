"""备份 CLI 与进程内直调操作：校验、执行、列举、预览、远程测试与恢复。"""
from __future__ import annotations

from .common import CONFIG_PATH, Config, _friendly_err, _run_cli
from .settings import get_config


def validate() -> dict:
    return _run_cli(["validate"])


def run_once() -> dict:
    return _run_cli(["run"])


def run_task(index: int) -> dict:
    """只执行一个备份目标（用它自己的数据源与定时目标）。"""
    return _run_cli(["run-task", "--index", str(index)])


def list_runs() -> dict:
    return _run_cli(["list"])


def list_records() -> dict:
    return _run_cli(["records"])


def inspect(run_id: str) -> dict:
    """只读读取某个备份的内容树（知识库/文档 + 文件目录），供恢复界面预览。"""
    from backup import core
    cfg = Config.from_dict(get_config(), CONFIG_PATH)
    return core.inspect_run(cfg, run_id)


def test_remote(name: str, probe: bool = False) -> dict:
    args = ["test-remote", "--name", name]
    if probe:
        args.append("--probe")
    return _run_cli(args)


def test_remote_draft(remote: dict, probe: bool = False) -> dict:
    """用表单临时配置测试连接（不落盘、不写入当前配置）。

    在进程内直接调用 core，避免起子进程把 traceback 暴露给前端。
    """
    from backup import core
    base = get_config()
    tmp = dict(base)
    tmp["remotes"] = [remote]
    cfg = Config.from_dict(tmp, CONFIG_PATH)
    name = remote.get("name") or "draft"
    try:
        return core.test_remote(cfg, name, upload_probe=probe)
    except Exception as e:
        raise ValueError(_friendly_err(e)) from e


def restore(payload: dict) -> dict:
    run_id = payload.get("run_id")
    if not run_id:
        raise ValueError("缺少 run_id")
    args = ["restore", "--run", str(run_id)]
    if payload.get("sqlite"):
        args.append("--sqlite")
    if payload.get("sqlite_target"):
        args += ["--sqlite-target", str(payload["sqlite_target"])]
    if payload.get("pg_clean"):
        args.append("--pg-clean")
    if payload.get("restore_files"):
        args.append("--restore-files")
    if payload.get("files_to"):
        args += ["--files-to", str(payload["files_to"])]
    if payload.get("source_remote"):
        args += ["--source-remote", str(payload["source_remote"])]
    if payload.get("tables"):
        tables = payload["tables"]
        if isinstance(tables, list):
            tables = ",".join(str(t) for t in tables)
        args += ["--tables", str(tables)]
    if payload.get("kb_ids"):
        kb = payload["kb_ids"]
        args += ["--kb-ids", ",".join(str(int(x)) for x in kb)]
    if payload.get("doc_ids"):
        docs = payload["doc_ids"]
        args += ["--doc-ids", ",".join(str(int(x)) for x in docs)]
    if payload.get("file_paths") is not None:
        paths = payload["file_paths"]
        if isinstance(paths, list) and paths:
            args += ["--file-paths", "|".join(str(p) for p in paths)]
    return _run_cli(args)
