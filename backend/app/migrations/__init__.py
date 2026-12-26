"""数据库幂等迁移：补列 / 重建表 / 回填，全部可重复执行，旧库升级与全新初始化共用。"""
from .common import _dedup_token_names, _drop_kb_fk, ensure_columns
from .kb import _migrate_kb_rerank
from .profiles import _migrate_profile_scope, _migrate_profiles, _rebuild_profile_table
from .team import _backfill_audit_team, _migrate_team

__all__ = [
    "_backfill_audit_team",
    "_dedup_token_names",
    "_drop_kb_fk",
    "_migrate_kb_rerank",
    "_migrate_profile_scope",
    "_migrate_profiles",
    "_migrate_team",
    "_rebuild_profile_table",
    "ensure_columns",
]
