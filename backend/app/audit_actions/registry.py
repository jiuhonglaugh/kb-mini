"""审计动作总表与查询函数（单一来源）。"""
from __future__ import annotations

from .actions_account import ACCOUNT_ACTIONS
from .actions_admin import ADMIN_ACTIONS
from .actions_devtools import DEVTOOLS_ACTIONS
from .actions_kb import KB_ACTIONS
from .actions_ops import OPS_ACTIONS
from .actions_retrieval import OTHER_ACTIONS, RETRIEVAL_ACTIONS
from .actions_team import TEAM_ACTIONS
from .actions_tuning import TUNING_ACTIONS

# code: 审计动作名（与 auth.audit 第三个参数一致）
# label: 审计日志页显示的中文短标签
# desc: 一句话说明
# group: 归属分组（必须是 GROUPS 之一）
AUDIT_ACTIONS: list[dict] = [
    *ACCOUNT_ACTIONS,
    *KB_ACTIONS,
    *RETRIEVAL_ACTIONS,
    *DEVTOOLS_ACTIONS,
    *TUNING_ACTIONS,
    *TEAM_ACTIONS,
    *ADMIN_ACTIONS,
    *OPS_ACTIONS,
    *OTHER_ACTIONS,
]

_INDEX: dict[str, dict] = {a["code"]: a for a in AUDIT_ACTIONS}


def label(code: str) -> str:
    """动作名 → 中文短标签；未登记返回空字符串。"""
    item = _INDEX.get(code)
    return item["label"] if item else ""


def describe(code: str) -> dict:
    """动作名 → 完整条目（code / label / desc / group）；未登记返回空 dict。"""
    item = _INDEX.get(code)
    return dict(item) if item else {}


def all_actions() -> list[dict]:
    """按注册顺序返回全部动作（供接口与文档生成使用）。"""
    return [dict(a) for a in AUDIT_ACTIONS]


def codes() -> set[str]:
    return set(_INDEX)
