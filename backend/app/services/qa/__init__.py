"""业务服务层 / 问答与历史：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from __future__ import annotations

from .ask import _save_qa, ask
from .history import delete_qa, get_qa, list_qa_history, list_tests, list_tests_paged

__all__ = [
    "ask", "_save_qa", "list_tests", "list_tests_paged", "list_qa_history", "get_qa", "delete_qa",
]
