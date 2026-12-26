"""检索评测集与 A/B 批量评测服务。

把「主观肉眼看重排效果」变成可复现的量化对比：
- 评测集归个人所有，用例支持「期望命中文档」或「期望关键词」两种判据；
- 同一问题在未重排轨 / 已重排轨各跑一次（共用候选池与权限过滤），
  计算 Recall@K、MRR、nDCG@K、命中率与低分条数；
- 内部调用 services.retrieve(record=False)，不污染历史记录与审计日志；
- 每次运行完整落库，支持查看逐题明细与历史趋势。

拆分为同名包 ``app/services`` 之外的独立服务包：
- ``common``：常量、解析与权限辅助；
- ``datasets``：评测集与用例 CRUD、批量导入；
- ``metrics``：单题指标与汇总；
- ``runs``：评测执行、运行记录查询与删除；
- ``from_feedback``：差评转评测用例；
- ``rebind``：失效期望文档扫描与重绑。

对外导出保持不变，调用方仍按 ``eval_service.xxx`` 使用。
"""
from __future__ import annotations

from .common import (
    MAX_CASES,
    _case_input,
    _get_dataset,
    _json_loads,
    _normalize_case,
    _parse_expected_docs,
    _require_editable,
    _split_keywords,
)
from .datasets import (
    add_case,
    add_cases_bulk,
    create_dataset,
    delete_case,
    delete_dataset,
    get_dataset,
    list_datasets,
    update_case,
    update_dataset,
)
from .from_feedback import create_case_from_feedback
from .metrics import _case_metrics, _dcg, _run_track, _track_summary
from .rebind import _old_doc_name_guess, rebind_doc_refs, stale_doc_refs
from .runs import (
    _TRACKS,
    _get_run_row,
    _normalize_run_summary,
    delete_run,
    get_run,
    list_runs,
    run_eval,
)

__all__ = [
    "MAX_CASES",
    "add_case",
    "add_cases_bulk",
    "create_case_from_feedback",
    "create_dataset",
    "delete_case",
    "delete_dataset",
    "delete_run",
    "get_dataset",
    "get_run",
    "list_datasets",
    "list_runs",
    "rebind_doc_refs",
    "run_eval",
    "stale_doc_refs",
    "update_case",
    "update_dataset",
    "_TRACKS",
    "_case_input",
    "_case_metrics",
    "_dcg",
    "_get_dataset",
    "_get_run_row",
    "_json_loads",
    "_normalize_case",
    "_normalize_run_summary",
    "_old_doc_name_guess",
    "_parse_expected_docs",
    "_require_editable",
    "_run_track",
    "_split_keywords",
    "_track_summary",
]
