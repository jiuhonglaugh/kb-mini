"""审计动作字典（单一来源）。

- 代码里 `auth.audit(..., action)` 用到的每个动作名都必须在此登记
  （`backend/docs_gen_test.py` 会静态扫描全部审计调用并校验）；
- 审计日志页的中文标签与说明通过 `GET /api/audit/actions` 读取本字典，前端不再各自维护；
- `docs/审计动作.md` 由 `tools/gen_docs.py` 从本文件生成，请勿手改该文档。

新增审计动作时：先在这里加一项（code / label / desc / group），再在代码里写 audit(...)。
"""
from __future__ import annotations

from .groups import GROUPS
from .registry import (
    AUDIT_ACTIONS,
    _INDEX,
    all_actions,
    codes,
    describe,
    label,
)

__all__ = [
    "AUDIT_ACTIONS",
    "GROUPS",
    "_INDEX",
    "all_actions",
    "codes",
    "describe",
    "label",
]
