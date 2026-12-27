"""用户反馈闭环：采集、归因、统计与工作台查询。

两类反馈入口，共用本表与统计口径：
- 网页人工反馈（channel='web', source='user'）：测试问答 / 历史详情点 👍/👎，挂 qa_history.id（qa_id）；
- 外部渠道模型自动回传（channel in mcp/rest, source='model'）：MCP retrieve 返回 interaction_id，
  Agent 模型回答后调用 submit_feedback 工具回传，挂 agent_interactions.id。

反馈写入时快照 query / kb_id / hit / top_score / rerank / cause / doc_names，
统计、工作台、差评转评测用例、调参建议都只读 feedback 表（+ 知识库名）。

拆分为同名包：
- ``common``：常量、原因标签、归因计算与输出序列化；
- ``write``：提交 / 撤回 / 标记已处理 / 关联评测用例；
- ``read``：单条查询与历史列表挂载；
- ``stats``：空间口径过滤、概览汇总、工作台列表与最近差评。

对外导出保持不变，调用方仍按 ``feedback_service.xxx`` 使用。
"""
from __future__ import annotations

from .common import (
    CAUSES,
    MAX_ANSWER,
    MAX_COMMENT,
    MAX_REASON_ITEMS,
    MODEL_REASONS,
    REASONS,
    _clamp_days,
    _feedback_out,
    _in_clause,
    _last_days,
    _low_line,
    _validate_payload,
    compute_cause,
    normalize_reasons,
    reason_codes,
    reason_labels,
    reasons_catalog,
)
from .read import attach_ratings, get_feedback
from .stats import (
    _decorate,
    _kb_label,
    _scope_cond,
    _scope_label,
    _scoped_rows,
    list_feedback,
    recent_negative,
    summary,
)
from .write import (
    _snapshot_from_qa,
    mark_linked,
    reclassify_feedback,
    set_handled,
    submit_feedback,
    submit_interaction_feedback,
    withdraw_feedback,
)

__all__ = [
    "CAUSES",
    "MAX_ANSWER",
    "MAX_COMMENT",
    "MAX_REASON_ITEMS",
    "MODEL_REASONS",
    "REASONS",
    "attach_ratings",
    "compute_cause",
    "get_feedback",
    "list_feedback",
    "mark_linked",
    "normalize_reasons",
    "reason_codes",
    "reason_labels",
    "reasons_catalog",
    "recent_negative",
    "reclassify_feedback",
    "set_handled",
    "submit_feedback",
    "submit_interaction_feedback",
    "summary",
    "withdraw_feedback",
    "_clamp_days",
    "_decorate",
    "_feedback_out",
    "_in_clause",
    "_kb_label",
    "_last_days",
    "_low_line",
    "_scope_cond",
    "_scope_label",
    "_scoped_rows",
    "_snapshot_from_qa",
    "_validate_payload",
]
