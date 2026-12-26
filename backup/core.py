"""备份编排核心：创建备份、上传远程、保留清理、恢复、列举。

本地目录布局：
    <backup_root>/
        sqlite/<run_id>-kb.sqlite3
        postgres/<run_id>-pg_<db>.dump
        files/<run_id>-<name>.tar.gz
        manifests/<run_id>.json
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import tarfile
from datetime import datetime
from pathlib import Path

from .config import Config, Retention, PROJECT_DIR, _resolve_path
from .db.sqlite import backup_sqlite
from .db.postgres import backup_postgres
from .models import Artifact, BackupRun, new_run_id, group_key
from .remote import create_remote, RemoteBase
from . import retention as ret


def _retention_map(cfg: Config) -> dict[str, Retention]:
    return {
        "sqlite": cfg.sqlite.retention,
        "postgres": cfg.postgres.retention,
        "files": cfg.files.retention,
    }


def _remote_address(rcfg) -> str:
    """给远程目标生成可读的目标地址（用于记录列表）。"""
    t = rcfg.type
    if t == "local":
        return rcfg.path
    if t == "s3":
        base = f"s3://{rcfg.bucket}"
        if getattr(rcfg, "prefix", ""):
            base += "/" + rcfg.prefix.strip("/")
        return base + f"  [{rcfg.endpoint}]"
    if t == "ssh":
        at = f"{rcfg.username}@" if rcfg.username else ""
        return f"{at}{rcfg.host}:{rcfg.port}:{rcfg.remote_dir}"
    if t == "webdav":
        return rcfg.url
    return ""


def create_backup(cfg: Config, progress=None, *, task_name: str = "",
                  trigger: str = "manual", sources=None,
                  only_remote_index: int | None = None) -> BackupRun:
    """执行一次备份，返回本次 BackupRun。progress(msg) 可选，用于回传进度。

    task_name/trigger 用于记录列表展示（手动 / 定时 / 启动）。
    sources: 可选的 SourcesCfg，只备份其中选中的数据源（单任务立即备份用）；
             为 None 时按全局 cfg 的数据源开关（原行为）。
    only_remote_index: 指定时只上传到该下标的远程目标；为 None 时上传全部启用目标。
    备份开始即落盘 running 状态，使列表能看到“备份中”。
    """
    def emit(msg: str):
        if progress:
            progress(msg)
        run.logs.append(msg)

    # 备份内容开关：单任务用 sources 覆盖，否则沿用全局配置
    # database 不区分类型——自动备份当前启用的那个库（sqlite 优先，否则 postgres）
    if sources is not None:
        do_database = sources.database
        do_uploads = sources.uploads
    else:
        do_database = cfg.sqlite.enabled or cfg.postgres.enabled
        do_uploads = cfg.files.enabled
    do_sqlite = do_database and cfg.sqlite.enabled
    do_postgres = do_database and cfg.postgres.enabled

    run_id = new_run_id(cfg.timestamp_format)
    now = datetime.now().isoformat(timespec="seconds")
    run = BackupRun(
        run_id=run_id, created_at=now, status="running",
        task_name=task_name or ("定时备份" if trigger == "schedule" else "手动备份"),
        trigger=trigger, started_at=now,
    )
    root = cfg.backup_root
    for d in ("sqlite", "postgres", "files", "manifests"):
        (root / d).mkdir(parents=True, exist_ok=True)
    mf_path = root / "manifests" / f"{run_id}.json"
    emit(f"任务[{run.task_name}]开始，run_id={run_id}")
    run.write_manifest(mf_path)  # 先落盘“备份中”

    # 1) 数据库
    if do_sqlite:
        emit("正在生成 SQLite 快照…")
        try:
            art = backup_sqlite(_resolve_path(cfg.sqlite.source), root / "sqlite",
                                run_id, cfg.sqlite.filename)
            run.artifacts.append(art)
            emit(f"SQLite 快照完成（{art.size / 1024 / 1024:.1f} MB）")
        except Exception as e:
            run.status = "partial"
            run.error += f"SQLite 备份失败: {e}; "
            emit(f"SQLite 备份失败: {e}")

    if do_postgres:
        emit("正在执行 pg_dump…")
        try:
            art = backup_postgres(cfg.postgres, root / "postgres", run_id)
            run.artifacts.append(art)
            emit(f"pg_dump 完成（{art.size / 1024 / 1024:.1f} MB）")
        except Exception as e:
            run.status = "partial"
            run.error += f"PostgreSQL 备份失败: {e}; "
            emit(f"PostgreSQL 备份失败: {e}")

    # 2) 上传文件目录
    if do_uploads:
        for dcfg in cfg.files.dirs:
            src = _resolve_path(dcfg.path)
            if not src.exists():
                run.status = "partial"
                run.error += f"文件目录不存在: {src}; "
                emit(f"文件目录不存在: {src}")
                continue
            emit(f"正在打包文件目录 {dcfg.name}…")
            out = root / "files" / f"{run_id}-{dcfg.name}.tar.gz"
            with tarfile.open(out, "w:gz") as tf:
                tf.add(src, arcname=dcfg.name)
            art = Artifact(kind=f"files-{dcfg.name}", filename=out.name, path=out)
            art.finish()
            run.artifacts.append(art)
            emit(f"文件包完成（{art.size / 1024 / 1024:.1f} MB）")

    if not run.artifacts:
        run.status = "failed"
        emit("没有生成任何备份产物，任务失败")

    # 本地产物只是上传中转（同时供恢复使用），不作为独立备份目标记录。
    # 备份记录只反映实际配置的备份目标（remote）；想本地也留一份，配置 local 类型任务即可。
    run.write_manifest(mf_path)

    # 3) 本地保留清理
    removed = ret.prune_local(root, _retention_map(cfg), cfg.timestamp_format)
    if removed:
        emit(f"本地保留清理：删除 {len(removed)} 个旧备份")

    # 4) 远程上传 + 远程保留
    for idx, rcfg in enumerate(cfg.remotes):
        if not rcfg.enabled:
            continue
        if only_remote_index is not None and idx != only_remote_index:
            continue
        addr = _remote_address(rcfg)
        emit(f"正在上传到远程[{rcfg.name}]（{rcfg.type}）→ {addr}")
        try:
            with create_remote(rcfg) as remote:
                for art in run.artifacts:
                    remote.upload(art.path, group_key(art.kind), art.filename)
                # 远程保留：按 kind 分组清理
                kinds = {group_key(a.kind) for a in run.artifacts}
                for kind in kinds:
                    items = remote.list_objects(kind)
                    for key in ret.select_remote_prune(items, rcfg.retention, cfg.timestamp_format):
                        remote.delete(key)
            emit(f"远程[{rcfg.name}]上传完成")
            run.targets.append({
                "scope": "remote", "type": rcfg.type, "name": rcfg.name,
                "address": addr, "status": "ok",
                "size": sum(a.size for a in run.artifacts),
                "error": "", "kinds": [a.kind for a in run.artifacts],
            })
        except Exception as e:
            if run.status == "running":
                run.status = "partial"
            run.error += f"远程[{rcfg.name}]失败: {e}; "
            emit(f"远程[{rcfg.name}]失败: {e}")
            run.targets.append({
                "scope": "remote", "type": rcfg.type, "name": rcfg.name,
                "address": addr, "status": "failed", "size": 0,
                "error": str(e), "kinds": [],
            })

    # 没有出现任何失败则标记成功（初始为 running）
    if run.status == "running":
        run.status = "ok"
    run.finished_at = datetime.now().isoformat(timespec="seconds")
    emit(f"任务结束，状态={run.status}")
    run.write_manifest(mf_path)  # 写入最终状态
    return run


def list_runs(cfg: Config) -> list[dict]:
    """列举本地备份（从 manifest 读）。"""
    root = cfg.backup_root / "manifests"
    out = []
    if not root.exists():
        return out
    for mf in sorted(root.glob("*.json"), reverse=True):
        try:
            out.append(json.loads(mf.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


def _inspect_tables(con: sqlite3.Connection) -> list[dict]:
    """列出业务表的名称、行数、列（名称+类型），供恢复勾选与结构预览。"""
    from .db.sqlite import RESTORE_ORDER
    names = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    # 按恢复依赖顺序排，未知表追加在后
    names.sort(key=lambda n: (RESTORE_ORDER.index(n) if n in RESTORE_ORDER else len(RESTORE_ORDER), n))
    out: list[dict] = []
    label = {
        "users": "用户", "api_tokens": "API Token", "knowledge_bases": "知识库",
        "documents": "文档", "chunks": "切片", "app_meta": "系统设置",
        "audit_logs": "审计日志", "retrieval_tests": "检索测试", "qa_history": "问答历史",
        "embedding_profiles": "向量接口", "qa_profiles": "问答配置",
        "token_doc_permissions": "Token文档权限", "chunk_methods": "切块方法",
        "chunk_method_groups": "切块分组",
    }
    # 这几张表属于"知识库数据"，改由左侧树按文档/知识库勾选控制；其余为"系统数据"。
    kb_tables = {"knowledge_bases", "documents", "chunks", "token_doc_permissions"}
    for name in names:
        try:
            count = con.execute(f"SELECT count(*) FROM [{name}]").fetchone()[0]
            cols = [{"name": r[1], "type": r[2]} for r in con.execute(f"PRAGMA table_info([{name}])")]
        except sqlite3.Error:
            count, cols = 0, []
        out.append({"name": name, "label": label.get(name, name), "count": count,
                    "columns": cols, "group": "kb" if name in kb_tables else "sys"})
    return out


def _tree_from_paths(paths: list[str]) -> list[dict]:
    """把一组 '/' 分隔的路径组装成可折叠的树节点。文件带 size，目录带 children。"""
    root: dict = {"children": {}}
    for raw in paths:
        parts = [p for p in raw.split("/") if p and p != "."]
        if not parts:
            continue
        node = root
        for i, part in enumerate(parts):
            is_file = i == len(parts) - 1 and not raw.endswith("/")
            slot = node["children"].setdefault(part, {
                "name": part, "type": "file" if is_file else "dir",
                "children": {}, "size": 0,
            })
            node = slot
    def to_list(node: dict, prefix: str) -> list[dict]:
        out = []
        for child in node["children"].values():
            path = f"{prefix}/{child['name']}" if prefix else child["name"]
            item = {"name": child["name"], "type": child["type"],
                    "path": path, "key": f"path:{path}"}
            if child["type"] == "dir":
                kids = to_list(child, path)
                item["children"] = kids
                item["count"] = len(kids)
            else:
                item["size"] = child["size"]
            out.append(item)
        return out
    return to_list(root, "")


def inspect_run(cfg: Config, run_id: str) -> dict:
    """只读地读取某个 run 的备份内容，供恢复界面预览。不修改任何数据。

    返回 {"run_id", "database": {...}, "files": {...}}：
      - database: 从 sqlite 快照读出的 知识库 -> 文档 树（kinds 含 sqlite 时）
      - files: 从 files-*.tar.gz 读出的目录树
    """
    result: dict = {
        "run_id": run_id,
        "database": {"available": False, "kinds": [], "tree": [], "tables": [], "note": ""},
        "files": {"available": False, "tree": [], "note": ""},
    }
    mf = cfg.backup_root / "manifests" / f"{run_id}.json"
    if not mf.exists():
        result["database"]["note"] = "未找到该备份的清单文件"
        result["files"]["note"] = "未找到该备份的清单文件"
        return result
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except Exception as e:
        result["database"]["note"] = f"清单读取失败: {e}"
        result["files"]["note"] = f"清单读取失败: {e}"
        return result

    kinds = [a.get("kind", "") for a in data.get("artifacts", [])]

    # 数据库：SQLite 快照里的 知识库 -> 文档 树
    if "sqlite" in kinds:
        result["database"]["kinds"].append("SQLite")
        art = find_artifact(cfg, run_id, "sqlite")
        if art and art.exists():
            try:
                con = sqlite3.connect(f"file:{art}?mode=ro", uri=True)
                con.row_factory = sqlite3.Row
                try:
                    rows = con.execute(
                        "SELECT k.id AS kid, k.name AS kname, d.id AS did, "
                        "d.filename AS fname, d.chunk_count AS chunks "
                        "FROM knowledge_bases k LEFT JOIN documents d ON d.kb_id = k.id "
                        "ORDER BY k.id, d.id"
                    ).fetchall()
                    tables_info = _inspect_tables(con)
                finally:
                    con.close()
                kb_map: dict = {}
                for r in rows:
                    kid = r["kid"]
                    if kid not in kb_map:
                        kb_map[kid] = {
                            "name": r["kname"] or f"知识库#{kid}", "type": "kb",
                            "id": kid, "key": f"kb:{kid}",
                            "children": [], "count": 0,
                        }
                    if r["did"] is not None:
                        kb_map[kid]["children"].append({
                            "name": r["fname"] or f"文档#{r['did']}",
                            "type": "doc", "id": r["did"], "kb_id": kid,
                            "key": f"doc:{r['did']}", "count": r["chunks"] or 0,
                        })
                        kb_map[kid]["count"] += 1
                result["database"]["tree"] = list(kb_map.values())
                result["database"]["available"] = True
                # 所有业务表的结构概览（名称 / 行数 / 列），供恢复时按表勾选
                result["database"]["tables"] = tables_info
            except Exception as e:
                result["database"]["note"] = f"快照读取失败: {e}"
        else:
            result["database"]["note"] = "数据库产物文件缺失（可能已被移动或清理）"
    if "postgres" in kinds:
        result["database"]["kinds"].append("PostgreSQL")
        result["database"]["note"] = "PostgreSQL 为逻辑导出，无法列出文档树"

    # 文件：所有 files-* 产物 tar 包内的目录树
    paths: list[str] = []
    for a in data.get("artifacts", []):
        if not a.get("kind", "").startswith("files-"):
            continue
        arc = cfg.backup_root / "files" / a["filename"]
        if not arc.exists():
            result["files"]["note"] = "文件产物缺失"
            continue
        try:
            with tarfile.open(arc, "r:gz") as tf:
                for m in tf.getmembers():
                    paths.append(m.name + ("/" if m.isdir() else ""))
        except Exception as e:
            result["files"]["note"] = f"文件包读取失败: {e}"
    if paths:
        result["files"]["tree"] = _tree_from_paths(paths)
        result["files"]["available"] = True

    return result


def list_records(cfg: Config) -> list[dict]:
    """列举全部备份记录（本地 + 远程），每条目标一行，供前端表格展示。

    兼容旧 manifest：若没有 targets 字段，则按 artifacts 生成一条本地记录。
    """
    records: list[dict] = []
    for run in list_runs(cfg):
        run_id = run.get("run_id", "")
        created = run.get("created_at", "")
        task_name = run.get("task_name") or "备份任务"
        trigger = run.get("trigger", "manual")
        logs = run.get("logs", [])
        artifacts = run.get("artifacts", [])
        targets = run.get("targets")
        if not targets:
            # 旧格式兼容：只有本地一条
            targets = [{
                "scope": "local", "type": "local", "name": "本地存储",
                "address": str(cfg.backup_root), "status": run.get("status", "ok"),
                "size": sum(a.get("size", 0) for a in artifacts),
                "error": run.get("error", ""), "kinds": [a.get("kind", "") for a in artifacts],
            }]
        # 过滤自动中转的"本地存储"记录：本地产物只是上传中转/恢复依据，
        # 不是用户配置的备份目标。仅当本次还有其他目标时过滤，纯本地备份仍保留。
        real_targets = [t for t in targets
                        if not (t.get("scope") == "local" and t.get("name") == "本地存储")]
        if real_targets:
            targets = real_targets
        for idx, t in enumerate(targets):
            records.append({
                "key": f"{run_id}|{t.get('scope', 'local')}|{t.get('name', idx)}",
                "run_id": run_id,
                "task_name": task_name,
                "trigger": trigger,
                "created_at": created,
                "started_at": run.get("started_at", ""),
                "finished_at": run.get("finished_at", ""),
                "scope": t.get("scope", "local"),
                "target_type": t.get("type", "local"),
                "target_name": t.get("name", ""),
                "address": t.get("address", ""),
                "status": t.get("status", run.get("status", "ok")),
                "size": t.get("size", 0),
                "error": t.get("error", ""),
                "kinds": t.get("kinds", []),
                "logs": logs,
            })
    return records


def find_artifact(cfg: Config, run_id: str, kind: str) -> Path | None:
    """按 run_id + kind 找本地产物文件。"""
    mf = cfg.backup_root / "manifests" / f"{run_id}.json"
    if not mf.exists():
        return None
    data = json.loads(mf.read_text(encoding="utf-8"))
    for a in data.get("artifacts", []):
        if a["kind"] == kind:
            return cfg.backup_root / group_key(kind) / a["filename"]
    return None


def fetch_artifacts_from_remote(cfg: Config, run_id: str, remote_name: str) -> list[str]:
    """从指定远程目标把某次备份的产物拉回本地产物目录。

    返回拉回的本地相对路径列表。产物在远程的 key 为 <group_key>/<filename>，
    与上传时一致。找不到远程目标或清单时抛错。
    """
    rcfg = next((r for r in cfg.remotes if r.name == remote_name), None)
    if not rcfg:
        raise ValueError(f"未找到远程目标: {remote_name}")
    mf = cfg.backup_root / "manifests" / f"{run_id}.json"
    if not mf.exists():
        raise FileNotFoundError(f"未找到 {run_id} 的备份清单，无法从远程恢复")
    data = json.loads(mf.read_text(encoding="utf-8"))
    artifacts = data.get("artifacts", [])
    if not artifacts:
        raise ValueError(f"{run_id} 的清单中没有可恢复的产物")
    pulled: list[str] = []
    with create_remote(rcfg) as remote:
        for a in artifacts:
            kind = a.get("kind", "")
            filename = a.get("filename", "")
            if not kind or not filename:
                continue
            key = f"{group_key(kind)}/{filename}"
            local_path = cfg.backup_root / group_key(kind) / filename
            local_path.parent.mkdir(parents=True, exist_ok=True)
            remote.download(key, local_path)
            pulled.append(str(local_path.relative_to(cfg.backup_root)))
    if not pulled:
        raise ValueError(f"远程目标[{remote_name}]上未找到 {run_id} 的任何产物")
    return pulled


def restore(cfg: Config, run_id: str, *, restore_sqlite_db: bool = False,
            sqlite_target: str = "", postgres_clean: bool = False,
            restore_files: bool = False, files_to: str = "", source_remote: str = "",
            tables: list[str] | None = None,
            kb_ids: list[int] | None = None, doc_ids: list[int] | None = None,
            file_paths: list[str] | None = None) -> dict:
    """恢复指定 run 的产物。可组合：恢复 sqlite 库 / pg 库 / 解包文件。

    source_remote: 非空时先从该远程目标把产物拉回本地，再恢复（本地产物丢失时用）。
    restore_files: 恢复上传文件。目标目录由配置 files.dirs[].path 推导（固定），
        不需用户指定；files_to 仅作向后兼容的显式覆盖。
    tables: 非空时按表恢复 sqlite（只覆盖选中的表）；为空则整库覆盖。
    kb_ids/doc_ids: 非空时按知识库/文档范围恢复（合并式，只覆盖选中项及关联切片）。
    file_paths: 非空时只解包这些路径（目录前缀匹配其下全部文件）；为空则全量解包。
    """
    from .db.sqlite import restore_sqlite, restore_sqlite_tables, restore_sqlite_scoped
    from .db.postgres import restore_postgres

    result: dict = {"run_id": run_id, "actions": []}

    if source_remote:
        pulled = fetch_artifacts_from_remote(cfg, run_id, source_remote)
        result["actions"].append(f"已从远程[{source_remote}]拉回 {len(pulled)} 个产物")

    if restore_sqlite_db:
        art = find_artifact(cfg, run_id, "sqlite")
        if not art:
            raise FileNotFoundError(f"未找到 {run_id} 的 SQLite 产物")
        target = _resolve_path(sqlite_target or cfg.sqlite.source)
        # 知识库相关表由树（kb_ids/doc_ids）勾选控制，不允许再被 tables 整表覆盖
        kb_tables = {"knowledge_bases", "documents", "chunks", "token_doc_permissions"}
        scoped_tables = kb_tables if (kb_ids or doc_ids) else set()
        sys_tables = [t for t in (tables or []) if t not in scoped_tables]
        if kb_ids or doc_ids:
            info = restore_sqlite_scoped(art, target, kb_ids=kb_ids, doc_ids=doc_ids)
            result["actions"].append(
                f"已按范围恢复 {len(info['kb_ids'])} 个知识库 / {len(info['doc_ids'])} 个文档")
            if sys_tables:
                done = restore_sqlite_tables(art, target, sys_tables)
                result["actions"].append(f"已按表恢复系统数据 {len(done)} 张: {', '.join(done)}")
        elif sys_tables:
            done = restore_sqlite_tables(art, target, sys_tables)
            result["actions"].append(f"已按表恢复 {len(done)} 张表: {', '.join(done)}")
        else:
            restore_sqlite(art, target)
            result["actions"].append(f"SQLite 已恢复到 {target}")

    if cfg.postgres.enabled:
        art = find_artifact(cfg, run_id, "postgres")
        if art:
            restore_postgres(cfg.postgres, art, clean=postgres_clean)
            result["actions"].append("PostgreSQL 已恢复")

    if restore_files:
        # 目标目录固定：每个文件目录配置 path（如 backend/data/uploads）的父目录，
        # 使包内 arcname（uploads/...）解包后正好还原到原位置。files_to 仅兼容旧调用。
        for dcfg in cfg.files.dirs:
            src_path = _resolve_path(dcfg.path)
            dest = _resolve_path(files_to) if files_to else src_path.parent
            dest.mkdir(parents=True, exist_ok=True)
            for mf_data in list_runs(cfg):
                if mf_data.get("run_id") != run_id:
                    continue
                for a in mf_data.get("artifacts", []):
                    if a["kind"] == f"files-{dcfg.name}":
                        arc = cfg.backup_root / "files" / a["filename"]
                        if not arc.exists():
                            raise FileNotFoundError(f"未找到文件产物 {arc}")
                        with tarfile.open(arc, "r:gz") as tf:
                            if file_paths is None:
                                tf.extractall(dest)
                                result["actions"].append(f"文件[{dcfg.name}]已恢复到 {src_path}")
                            else:
                                # 只解包选中的路径：目录路径匹配其下全部成员，文件路径精确匹配
                                wanted = [p.rstrip("/") for p in file_paths if p]
                                members = [m for m in tf.getmembers()
                                           if any(m.name.rstrip("/") == w or
                                                  m.name.rstrip("/").startswith(w + "/")
                                                  for w in wanted)]
                                safe = [m for m in members
                                        if not m.name.startswith("/") and ".." not in m.name.split("/")]
                                for m in safe:
                                    tf.extract(m, dest)
                                result["actions"].append(
                                    f"文件[{dcfg.name}]已按选择恢复 {len(safe)} 项到 {src_path}")
        return result
    elif files_to:
        # 向后兼容：仅给了 files_to（未带 restore_files）时按旧逻辑解包
        dest = _resolve_path(files_to)
        dest.mkdir(parents=True, exist_ok=True)
        for mf_data in list_runs(cfg):
            if mf_data.get("run_id") != run_id:
                continue
            for a in mf_data.get("artifacts", []):
                if a["kind"].startswith("files-"):
                    arc = cfg.backup_root / "files" / a["filename"]
                    with tarfile.open(arc, "r:gz") as tf:
                        tf.extractall(dest)
                    result["actions"].append(f"文件已解包到 {dest}")
        return result

    return result


def test_remote(cfg: Config, name: str, upload_probe: bool = False) -> dict:
    """测试远程连通性：列举一次；可选上传一个探针文件。"""
    rcfg = next((r for r in cfg.remotes if r.name == name), None)
    if not rcfg:
        raise ValueError(f"未找到远程配置: {name}")
    with create_remote(rcfg) as remote:
        probe_kind = "sqlite"
        items = remote.list_objects(probe_kind)
        info = {"name": name, "type": rcfg.type, "listed": len(items), "ok": True}
        if upload_probe:
            # 写到真实备份会用的同一目录（sqlite），才能真正测出写权限与建目录行为
            tmp = PROJECT_DIR / "backups" / ".probe.txt"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(f"probe {datetime.now().isoformat()}", encoding="utf-8")
            remote.upload(tmp, probe_kind, tmp.name)
            remote.delete(f"{probe_kind}/{tmp.name}")
            tmp.unlink(missing_ok=True)
            info["probe"] = "ok"
        return info
