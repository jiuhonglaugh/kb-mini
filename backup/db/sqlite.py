"""SQLite 在线快照。

用 sqlite3.Connection.backup() 生成一致性快照，服务运行中也可安全备份，
不直接拷贝可能被写入中的 .db 文件。注意：若数据库处于 WAL 模式，
backup API 会把 WAL 内容一并合入快照。
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from ..models import Artifact


def backup_sqlite(source: Path, dest: Path, run_id: str, filename: str) -> Artifact:
    if not source.exists():
        raise FileNotFoundError(f"SQLite 源文件不存在: {source}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    out = dest / f"{run_id}-{filename}"

    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(str(out))
    try:
        # progress 每页回调一次；这里不做输出，交给上层进度控制。
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    art = Artifact(kind="sqlite", filename=out.name, path=out)
    art.finish()
    return art


def restore_sqlite(backup_file: Path, target: Path) -> None:
    """把快照覆盖回目标库。调用方应确保服务已停止。"""
    if not backup_file.exists():
        raise FileNotFoundError(f"快照不存在: {backup_file}")
    target.parent.mkdir(parents=True, exist_ok=True)
    # 先校验是可读的 sqlite
    con = sqlite3.connect(f"file:{backup_file}?mode=ro", uri=True)
    try:
        ok = con.execute("select count(*) from sqlite_master").fetchone()[0]
        if ok < 0:
            raise ValueError("快照校验失败")
    finally:
        con.close()
    # 用复制而非移动：备份产物必须保留，否则恢复一次就把这份备份挪走、后续无法再恢复
    shutil.copy2(backup_file, target)


# 恢复顺序：父表在前、子表在后，避免外键顺序问题。
# sqlite_sequence 不在此列，单独同步；不在列表中的表（如未知扩展表）追加到最后。
RESTORE_ORDER = [
    "users", "app_meta", "audit_logs",
    "api_tokens", "embedding_profiles", "qa_profiles", "knowledge_bases",
    "chunk_methods", "chunk_method_groups", "retrieval_tests", "qa_history",
    "documents", "chunks", "token_doc_permissions",
]


def restore_sqlite_tables(backup_file: Path, target: Path, tables: list[str]) -> list[str]:
    """按表恢复：只把选中的表用备份数据覆盖，其余表保持当前库现状。

    - 用 ATTACH 把备份库挂到当前库，事务内逐表 DELETE + INSERT；
    - 按 RESTORE_ORDER（父→子）执行，恢复期间关闭外键检查；
    - 按两边列名交集插入，兼容表结构差异；
    - 同步 sqlite_sequence，避免恢复后新增数据主键冲突。
    返回实际恢复的表名列表。
    """
    if not backup_file.exists():
        raise FileNotFoundError(f"快照不存在: {backup_file}")
    if not tables:
        raise ValueError("未选择要恢复的数据表")

    con = sqlite3.connect(str(target), timeout=30)
    try:
        con.row_factory = sqlite3.Row
        # 校验：备份库可读 + 目标库包含所选表
        con.execute("ATTACH DATABASE ? AS bak", (str(backup_file.resolve()),))
        try:
            bak_tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            main_tables = {r[0] for r in con.execute(
                "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            unknown = [t for t in tables if t not in main_tables or t not in bak_tables]
            if unknown:
                raise ValueError(f"备份或当前库缺少这些表: {', '.join(unknown)}")

            order = [t for t in RESTORE_ORDER if t in tables]
            order += [t for t in tables if t not in order]

            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("BEGIN")
            done: list[str] = []
            try:
                for t in order:
                    bak_cols = {r[1] for r in con.execute(f"PRAGMA bak.table_info({t})")}
                    main_cols = [r[1] for r in con.execute(f"PRAGMA main.table_info({t})")]
                    cols = [c for c in main_cols if c in bak_cols]
                    if not cols:
                        raise ValueError(f"表 {t} 无可用公共列")
                    col_sql = ", ".join(f'"{c}"' for c in cols)
                    con.execute(f"DELETE FROM main.{t}")
                    con.execute(f"INSERT INTO main.{t} ({col_sql}) SELECT {col_sql} FROM bak.{t}")
                    done.append(t)

                # 同步自增序列：备份里各表的当前 seq 写回目标库
                try:
                    seq_rows = con.execute(
                        "SELECT name, seq FROM bak.sqlite_sequence").fetchall()
                except sqlite3.Error:
                    seq_rows = []
                for r in seq_rows:
                    if r["name"] in done:
                        con.execute("DELETE FROM main.sqlite_sequence WHERE name=?", (r["name"],))
                        con.execute("INSERT INTO main.sqlite_sequence(name, seq) VALUES(?, ?)",
                                    (r["name"], r["seq"]))
                con.commit()
            except Exception:
                con.rollback()
                raise
            finally:
                con.execute("PRAGMA foreign_keys=ON")
            return done
        finally:
            con.execute("DETACH DATABASE bak")
    finally:
        con.close()


def restore_sqlite_scoped(backup_file: Path, target: Path, *,
                          kb_ids: list[int] | None = None,
                          doc_ids: list[int] | None = None) -> dict:
    """按知识库/文档范围恢复（合并式，不覆盖整库）。

    只把选中的知识库、文档及其切片/权限用备份数据覆盖，其余保持当前库现状。
    - 选中知识库：连带恢复其下所有文档与切片；
    - 选中文档：连带恢复其所属知识库，避免孤儿；
    - 事务内按父→子顺序 DELETE 后 INSERT，关闭外键检查。
    返回 {"kb_ids": [...], "doc_ids": [...], "rows": {表名: 行数}}。
    """
    if not backup_file.exists():
        raise FileNotFoundError(f"快照不存在: {backup_file}")
    final_kb = set(int(x) for x in (kb_ids or []))
    final_doc = set(int(x) for x in (doc_ids or []))
    if not final_kb and not final_doc:
        raise ValueError("未选择要恢复的知识库或文档")

    con = sqlite3.connect(str(target), timeout=30)
    try:
        con.row_factory = sqlite3.Row
        con.execute("ATTACH DATABASE ? AS bak", (str(backup_file.resolve()),))
        try:
            bak_tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            main_tables = {r[0] for r in con.execute(
                "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            for t in ("knowledge_bases", "documents", "chunks", "token_doc_permissions"):
                if t not in bak_tables or t not in main_tables:
                    raise ValueError(f"备份或当前库缺少表: {t}")

            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("BEGIN")
            try:
                # 补全关联：选中 kb → 其全部 doc；选中 doc → 其所属 kb
                if final_kb:
                    ph = ",".join("?" * len(final_kb))
                    for r in con.execute(
                            f"SELECT id FROM bak.documents WHERE kb_id IN ({ph})", list(final_kb)):
                        final_doc.add(r[0])
                if final_doc:
                    ph = ",".join("?" * len(final_doc))
                    for r in con.execute(
                            f"SELECT DISTINCT kb_id FROM bak.documents WHERE id IN ({ph})", list(final_doc)):
                        if r[0] is not None:
                            final_kb.add(r[0])

                rows_done: dict[str, int] = {}

                def restore_rows(table: str, where_col: str, ids: set[int]) -> None:
                    if not ids:
                        return
                    bak_cols = [r[1] for r in con.execute(f"PRAGMA bak.table_info([{table}])")]
                    main_cols = [r[1] for r in con.execute(f"PRAGMA main.table_info([{table}])")]
                    if where_col not in bak_cols or where_col not in main_cols:
                        return
                    cols = [c for c in main_cols if c in bak_cols]
                    col_sql = ", ".join(f'[{c}]' for c in cols)
                    id_list = list(ids)
                    ph = ",".join("?" * len(id_list))
                    con.execute(f"DELETE FROM main.[{table}] WHERE [{where_col}] IN ({ph})", id_list)
                    con.execute(
                        f"INSERT INTO main.[{table}] ({col_sql}) "
                        f"SELECT {col_sql} FROM bak.[{table}] WHERE [{where_col}] IN ({ph})", id_list)
                    rows_done[table] = len(id_list)

                # 父→子顺序
                restore_rows("knowledge_bases", "id", final_kb)
                restore_rows("documents", "id", final_doc)
                restore_rows("chunks", "doc_id", final_doc)
                restore_rows("token_doc_permissions", "doc_id", final_doc)

                # 同步自增序列：取当前库与备份中相关行最大 id 的较大者，避免新增主键冲突
                def bump_seq(table: str, max_id: int | None) -> None:
                    try:
                        cur = con.execute("SELECT seq FROM main.sqlite_sequence WHERE name=?", (table,)).fetchone()
                        cur_seq = cur[0] if cur else 0
                        new_seq = max(cur_seq, max_id or 0)
                        if new_seq > cur_seq:
                            con.execute("DELETE FROM main.sqlite_sequence WHERE name=?", (table,))
                            con.execute("INSERT INTO main.sqlite_sequence(name, seq) VALUES(?, ?)", (table, new_seq))
                    except sqlite3.Error:
                        pass

                def max_bak_id(table: str, where_col: str, ids: set[int]):
                    if not ids:
                        return None
                    ph = ",".join("?" * len(ids))
                    return con.execute(
                        f"SELECT max(id) FROM bak.[{table}] WHERE [{where_col}] IN ({ph})",
                        list(ids)).fetchone()[0]

                bump_seq("knowledge_bases", max_bak_id("knowledge_bases", "id", final_kb))
                bump_seq("documents", max_bak_id("documents", "id", final_doc))
                bump_seq("chunks", max_bak_id("chunks", "doc_id", final_doc))

                con.commit()
            except Exception:
                con.rollback()
                raise
            finally:
                con.execute("PRAGMA foreign_keys=ON")
            return {"kb_ids": sorted(final_kb), "doc_ids": sorted(final_doc), "rows": rows_done}
        finally:
            con.execute("DETACH DATABASE bak")
    finally:
        con.close()
