"""接口注册表服务：向量化 / 问答 / 重排 / OCR 接口（支持个人私有与团队共享两种作用域）。

- scope=user：个人私有接口，owner 为 user_id；个人知识库/个人问答用。
- scope=team：团队共享接口，owner 为 team_id；团队知识库绑定、团队问答默认用，
  由团队 owner/admin（或系统管理员）维护，不再依赖某个人的账号。
- 删除接口前检查引用；被知识库引用则拒绝并回报具体知识库名称。
- 每个作用域每类接口各有且仅有一条默认。
- 提供 to_embedding_cfg / to_qa_cfg，把记录转成执行层（embedding.py / llm.py）需要的 cfg dict。
"""
from .adapters import (
    has_usable_qa_profile,
    resolve_rerank_profile,
    to_embedding_cfg,
    to_ocr_cfg,
    to_qa_cfg,
    to_rerank_cfg,
)
from .common import (
    KIND_EMBEDDING,
    KIND_OCR,
    KIND_QA,
    KIND_RERANK,
    SCOPE_TEAM,
    SCOPE_USER,
    _TABLE,
    _mask,
    _out,
    _owner_clause,
    _scope,
    _table,
)
from .query import (
    can_use_profile,
    default_profile,
    ensure_seed_profile,
    ensure_team_seed_profile,
    get_profile,
    get_profile_by_id,
    get_profile_raw,
    list_profiles,
    resolve_profile,
    resolve_team_profile,
)
from .write import create_profile, delete_profile, referenced_kbs, update_profile

__all__ = [
    "KIND_EMBEDDING", "KIND_QA", "KIND_RERANK", "KIND_OCR", "SCOPE_USER", "SCOPE_TEAM", "_TABLE",
    "_table", "_scope", "_owner_clause", "_mask", "_out",
    "list_profiles", "get_profile", "get_profile_raw", "get_profile_by_id",
    "can_use_profile", "default_profile", "ensure_seed_profile", "ensure_team_seed_profile",
    "resolve_profile", "resolve_team_profile",
    "create_profile", "update_profile", "referenced_kbs", "delete_profile",
    "to_embedding_cfg", "to_qa_cfg", "to_rerank_cfg", "to_ocr_cfg", "has_usable_qa_profile",
    "resolve_rerank_profile",
]
