"""数据库迁移通用工具：幂等补列、旧表去外键重建、token 名称去重。"""
from __future__ import annotations

import sqlite3


def ensure_columns(conn: sqlite3.Connection, table: str, specs: list[tuple[str, str]]) -> None:
    """幂等补列：specs 为 [(列名, 列定义 DDL)]，已存在的列跳过。"""
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    for col, ddl in specs:
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _drop_kb_fk(conn: sqlite3.Connection, table: str) -> None:
    """旧库的历史表 kb_id 带外键，跨库需存 0，故重建该表去掉外键（保留数据）。"""
    fks = conn.execute(f"PRAGMA foreign_key_list({table})").fetchall()
    if not any(r["from"] == "kb_id" for r in fks):
        return
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    col_sql = ", ".join(cols)
    conn.execute(f"PRAGMA foreign_keys=OFF")
    conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
    if table == "retrieval_tests":
        conn.execute("""CREATE TABLE retrieval_tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kb_id INTEGER NOT NULL DEFAULT 0,
            query TEXT NOT NULL, top_k INTEGER NOT NULL, threshold REAL NOT NULL,
            hybrid INTEGER NOT NULL DEFAULT 1, results_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    else:
        conn.execute("""CREATE TABLE qa_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kb_id INTEGER NOT NULL DEFAULT 0,
            query TEXT NOT NULL, answer TEXT NOT NULL, top_k INTEGER NOT NULL,
            threshold REAL NOT NULL, model TEXT NOT NULL DEFAULT '',
            sources_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    conn.execute(f"INSERT INTO {table} ({col_sql}) SELECT {col_sql} FROM {table}_old")
    conn.execute(f"DROP TABLE {table}_old")
    conn.execute(f"PRAGMA foreign_keys=ON")


def _dedup_token_names(conn: sqlite3.Connection) -> None:
    """同一用户下 token 名称去重，为旧库建立唯一索引做准备。

    只改同名中较新的记录（保留最早一条原名），追加 " (2)"、" (3)" 等后缀。
    """
    rows = conn.execute(
        "SELECT id, user_id, name FROM api_tokens ORDER BY user_id, id ASC"
    ).fetchall()
    seen: dict[tuple[int, str], int] = {}
    for r in rows:
        key = (r["user_id"], r["name"].strip())
        if key in seen:
            seen[key] += 1
            base = r["name"].strip()
            candidate = f"{base} ({seen[key]})"
            while conn.execute(
                "SELECT 1 FROM api_tokens WHERE user_id=? AND name=? AND id<>?",
                (r["user_id"], candidate, r["id"]),
            ).fetchone():
                seen[key] += 1
                candidate = f"{base} ({seen[key]})"
            conn.execute("UPDATE api_tokens SET name=? WHERE id=?", (candidate, r["id"]))
        else:
            seen[key] = 1
