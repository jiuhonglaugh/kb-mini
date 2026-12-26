"""接口（embedding / qa）迁移：旧全局设置转默认接口、作用域扩展与团队库改绑。"""
from __future__ import annotations

import sqlite3


def _migrate_profiles(conn: sqlite3.Connection) -> None:
    """把每个用户旧的全局设置转成一条默认接口，并回填旧知识库绑定。

    - 旧配置在 app_meta 的 user_settings:{user_id}（JSON），字段见 EDITABLE。
    - 每个用户各建一条默认 embedding/qa profile（已存在则跳过）。
    - 旧知识库按 (embed_url|embed_model|embed_dim) 快照匹配到该用户默认 profile 并回填。
    """
    import json

    # 1) knowledge_bases 补列（兼容建表前就存在的旧库）
    kcols = {r["name"] for r in conn.execute("PRAGMA table_info(knowledge_bases)").fetchall()}
    if "embed_profile_id" not in kcols:
        conn.execute("ALTER TABLE knowledge_bases ADD COLUMN embed_profile_id INTEGER")
    if "index_status" not in kcols:
        conn.execute("ALTER TABLE knowledge_bases ADD COLUMN index_status TEXT NOT NULL DEFAULT 'ready'")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_profile ON knowledge_bases(embed_profile_id)")

    rows = conn.execute("SELECT key, value FROM app_meta WHERE key LIKE 'user_settings:%'").fetchall()
    for row in rows:
        try:
            uid = int(row["key"].split(":", 1)[1])
            cfg = json.loads(row["value"])
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(cfg, dict):
            continue
        if conn.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() is None:
            continue

        # 默认向量化接口
        ep = conn.execute(
            "SELECT id FROM embedding_profiles WHERE user_id=? AND is_default=1 LIMIT 1", (uid,)
        ).fetchone()
        if ep is None:
            cur = conn.execute(
                """INSERT INTO embedding_profiles
                   (user_id, name, base_url, api_key, model, dimensions, batch_size, timeout, max_retries, is_default)
                   VALUES(?,?,?,?,?,?,?,?,?,1)""",
                (
                    uid, "默认向量化接口",
                    str(cfg.get("embedding_base_url", "")), str(cfg.get("embedding_api_key", "")),
                    str(cfg.get("embedding_model", "")), int(cfg.get("embedding_dimensions", 0) or 0),
                    int(cfg.get("embedding_batch_size", 32) or 32), float(cfg.get("embedding_timeout", 30.0) or 30.0), 3,
                ),
            )
            ep_id = cur.lastrowid
        else:
            ep_id = ep["id"]

        # 默认问答接口（仅在已配置 qa 地址时创建）
        qa_url = str(cfg.get("qa_base_url", "") or "")
        qp = conn.execute(
            "SELECT id FROM qa_profiles WHERE user_id=? AND is_default=1 LIMIT 1", (uid,)
        ).fetchone()
        if qp is None and qa_url:
            conn.execute(
                """INSERT INTO qa_profiles
                   (user_id, name, base_url, api_key, model, enabled, timeout, is_default)
                   VALUES(?,?,?,?,?,?,?,1)""",
                (
                    uid, "默认问答接口", qa_url, str(cfg.get("qa_api_key", "")),
                    str(cfg.get("qa_model", "") or "qwen-plus"),
                    int(bool(cfg.get("qa_enabled", True))), 60.0,
                ),
            )

        # 回填旧知识库：默认接口就是旧全局配置生成的向量，直接绑定
        conn.execute(
            """UPDATE knowledge_bases SET embed_profile_id=?, index_status='ready'
               WHERE user_id=? AND embed_profile_id IS NULL""",
            (ep_id, uid),
        )


def _rebuild_profile_table(conn: sqlite3.Connection, table: str) -> None:
    """接口表增加 scope/team_id/created_by：重建表去掉旧的 UNIQUE(user_id,name)。

    旧表保留全部数据且 id 不变（knowledge_bases.embed_profile_id 按 id 引用）。
    需在 PRAGMA foreign_keys=OFF 且非事务状态下执行（由调用方保证）。
    """
    is_emb = table == "embedding_profiles"
    tmp = f"{table}__new"
    conn.execute(f"DROP TABLE IF EXISTS {tmp}")
    if is_emb:
        conn.execute(f"""CREATE TABLE {tmp} (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            scope        TEXT NOT NULL DEFAULT 'user',
            user_id      INTEGER NOT NULL DEFAULT 0,
            team_id      INTEGER NOT NULL DEFAULT 0,
            created_by   INTEGER NOT NULL DEFAULT 0,
            name         TEXT NOT NULL,
            base_url     TEXT NOT NULL,
            api_key      TEXT NOT NULL DEFAULT '',
            model        TEXT NOT NULL DEFAULT '',
            dimensions   INTEGER NOT NULL DEFAULT 0,
            batch_size   INTEGER NOT NULL DEFAULT 32,
            timeout      REAL NOT NULL DEFAULT 30.0,
            max_retries  INTEGER NOT NULL DEFAULT 3,
            probe_text   TEXT NOT NULL DEFAULT '知识库向量化服务连通性探测',
            is_default   INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT NOT NULL DEFAULT (datetime('now')))""")
        cols = ("id, scope, user_id, team_id, created_by, name, base_url, api_key, model, "
                "dimensions, batch_size, timeout, max_retries, probe_text, is_default, created_at")
        sel = ("id, 'user', user_id, 0, user_id, name, base_url, api_key, model, "
               "dimensions, batch_size, timeout, max_retries, probe_text, is_default, created_at")
    else:
        conn.execute(f"""CREATE TABLE {tmp} (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            scope      TEXT NOT NULL DEFAULT 'user',
            user_id    INTEGER NOT NULL DEFAULT 0,
            team_id    INTEGER NOT NULL DEFAULT 0,
            created_by INTEGER NOT NULL DEFAULT 0,
            name       TEXT NOT NULL,
            base_url   TEXT NOT NULL,
            api_key    TEXT NOT NULL DEFAULT '',
            model      TEXT NOT NULL,
            enabled    INTEGER NOT NULL DEFAULT 1,
            timeout    REAL NOT NULL DEFAULT 60.0,
            is_default INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
        cols = "id, scope, user_id, team_id, created_by, name, base_url, api_key, model, enabled, timeout, is_default, created_at"
        sel = "id, 'user', user_id, 0, user_id, name, base_url, api_key, model, enabled, timeout, is_default, created_at"
    conn.execute(f"INSERT INTO {tmp} ({cols}) SELECT {sel} FROM {table}")
    conn.execute(f"DROP TABLE {table}")
    conn.execute(f"ALTER TABLE {tmp} RENAME TO {table}")
    if is_emb:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ep_user ON embedding_profiles(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ep_team ON embedding_profiles(team_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ep_user_name ON embedding_profiles(user_id, name) WHERE scope='user'")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ep_team_name ON embedding_profiles(team_id, name) WHERE scope='team'")
    else:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_qp_user ON qa_profiles(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_qp_team ON qa_profiles(team_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_qp_user_name ON qa_profiles(user_id, name) WHERE scope='user'")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_qp_team_name ON qa_profiles(team_id, name) WHERE scope='team'")


def _migrate_profile_scope(conn: sqlite3.Connection) -> None:
    """接口作用域迁移（幂等）：

    1. 旧接口表补 scope/team_id/created_by（重建表以去掉 UNIQUE(user_id,name)，id 不变）。
    2. 存量团队知识库：若仍绑定在个人接口上，把该接口复制成团队接口并改绑，
       让团队库不再依赖某个人的账号；每个团队只保留一条默认接口。
    """
    need_emb = "scope" not in {r["name"] for r in conn.execute("PRAGMA table_info(embedding_profiles)").fetchall()}
    need_qa = "scope" not in {r["name"] for r in conn.execute("PRAGMA table_info(qa_profiles)").fetchall()}
    if need_emb or need_qa:
        conn.commit()
        conn.execute("PRAGMA foreign_keys=OFF")
        try:
            if need_emb:
                _rebuild_profile_table(conn, "embedding_profiles")
            if need_qa:
                _rebuild_profile_table(conn, "qa_profiles")
        finally:
            conn.commit()
            conn.execute("PRAGMA foreign_keys=ON")
    # 作用域索引（新建库与迁移库都要有；幂等）
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ep_team ON embedding_profiles(team_id)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ep_user_name ON embedding_profiles(user_id, name) WHERE scope='user'")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_ep_team_name ON embedding_profiles(team_id, name) WHERE scope='team'")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_qp_team ON qa_profiles(team_id)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_qp_user_name ON qa_profiles(user_id, name) WHERE scope='user'")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_qp_team_name ON qa_profiles(team_id, name) WHERE scope='team'")

    # 2) 团队库绑定从个人接口迁移到团队接口（旧库可能还没补 team_id 列，跳过即可）
    kcols = {r["name"] for r in conn.execute("PRAGMA table_info(knowledge_bases)").fetchall()}
    if "team_id" not in kcols:
        return
    rows = conn.execute(
        """SELECT k.id AS kb_id, k.team_id, k.user_id AS kb_user_id, k.embed_profile_id AS pid,
                  p.name, p.base_url, p.api_key, p.model, p.dimensions, p.batch_size,
                  p.timeout, p.max_retries, p.probe_text, p.created_at
           FROM knowledge_bases k JOIN embedding_profiles p ON p.id = k.embed_profile_id
           WHERE k.team_id IS NOT NULL AND p.scope = 'user'"""
    ).fetchall()
    for r in rows:
        tid = int(r["team_id"])
        existing = conn.execute(
            "SELECT id FROM embedding_profiles WHERE scope='team' AND team_id=? AND name=?",
            (tid, r["name"]),
        ).fetchone()
        if existing:
            new_id = existing["id"]
        else:
            has_default = conn.execute(
                "SELECT 1 FROM embedding_profiles WHERE scope='team' AND team_id=? AND is_default=1", (tid,)
            ).fetchone()
            cur = conn.execute(
                """INSERT INTO embedding_profiles
                   (scope, user_id, team_id, created_by, name, base_url, api_key, model, dimensions,
                    batch_size, timeout, max_retries, probe_text, is_default, created_at)
                   VALUES('team', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (int(r["kb_user_id"]), tid, int(r["kb_user_id"]), r["name"], r["base_url"], r["api_key"],
                 r["model"], r["dimensions"], r["batch_size"], r["timeout"], r["max_retries"],
                 r["probe_text"], 1 if not has_default else 0, r["created_at"]),
            )
            new_id = cur.lastrowid
        conn.execute("UPDATE knowledge_bases SET embed_profile_id=? WHERE id=?", (new_id, r["kb_id"]))
