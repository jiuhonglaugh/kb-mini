"""调参建议：规则驱动、可解释、可一键应用（原 tuning_service.py 按职责拆包）。

输入样本（窗口默认 feedback_window_days=30 天）：
- feedback 表：该库的反馈量、好评/差评、差评原因分布、过时文档反馈；
- audit_logs：该库 retrieve/ask 的召回质量（未重排/已重排两轨）与未命中率；
- eval_runs：绑定该库的最新一次 A/B 评测增益；
- knowledge_bases：库当前重排绑定/倍率/过滤线与切块配置；
- profiles.resolve_rerank_profile：当前可用的重排接口（未绑定时作为推荐接口）。

规则编号：T0 样本不足 / T1 绑定重排 / T2 扩大候选池 / T3A 过滤线过高 / T3B 过滤线过低 /
T4 评测对比指引 / T5 切块检查 / T6 过时文档 / T7 重排无增益 / T8 整体有帮助率偏低。
可应用项只涉及 rerank_profile_id / rerank_candidate_multiplier / rerank_min_score，统一走 services.update_kb。
规则元数据（编号 / 名称 / 默认级别 / 建议形式 / 触发条件简述）统一登记在 common.py 的 RULES；
docs/调参规则.md 与《部署与使用文档》7.16 的规则表由 tools/gen_docs.py 从 RULES 生成。

- `common.py`：阈值与规则登记表常量、`_json_loads/_pct/_kb_ab_runs/_latest_ab_run/_same`
- `suggestions.py`：单库调参建议 `suggestions`（T0~T8 规则）
- `apply.py`：`overview` 总览与 `apply` 一键应用
- `verify.py`：应用效果验证（`_window_metrics/_verify/_application_out`）、`applications`、`revert_application`
"""
from __future__ import annotations

from .common import (
    ALLOWED_CHANGES,
    AUDIT_SAMPLE_MIN,
    LOW_RATIO_TRIGGER,
    MAX_MULTIPLIER,
    MAX_SUGGESTIONS,
    MIN_CALLS_TRACK,
    MIN_NO_HIT_CALLS,
    MIN_SCORE_CLEAR_BELOW,
    MIN_SCORE_RATIO,
    MIN_SCORE_STEP,
    NO_HIT_RATE_TRIGGER,
    OUTDATED_SHARE_TRIGGER,
    REASON_SHARE_TRIGGER,
    RULE_MODES,
    RULES,
    SEV_RANK,
    VERDICT_LABELS,
    VERIFY_HELPFUL_DELTA,
    VERIFY_MIN_CALLS,
    VERIFY_MIN_FEEDBACK,
    VERIFY_NO_HIT_DELTA,
    VERIFY_WINDOW_DAYS,
    _json_loads,
    _kb_ab_runs,
    _latest_ab_run,
    _pct,
    _same,
)
from .suggestions import suggestions
from .apply import apply, overview
from .verify import _application_out, _verify, _window_metrics, applications, revert_application

__all__ = [
    "suggestions",
    "overview",
    "apply",
    "applications",
    "revert_application",
    "RULES",
    "RULE_MODES",
    "SEV_RANK",
    "VERDICT_LABELS",
    "ALLOWED_CHANGES",
    "LOW_RATIO_TRIGGER",
    "NO_HIT_RATE_TRIGGER",
    "MIN_CALLS_TRACK",
    "MIN_NO_HIT_CALLS",
    "MAX_MULTIPLIER",
    "MIN_SCORE_STEP",
    "MIN_SCORE_RATIO",
    "MIN_SCORE_CLEAR_BELOW",
    "REASON_SHARE_TRIGGER",
    "OUTDATED_SHARE_TRIGGER",
    "AUDIT_SAMPLE_MIN",
    "MAX_SUGGESTIONS",
    "VERIFY_WINDOW_DAYS",
    "VERIFY_MIN_CALLS",
    "VERIFY_MIN_FEEDBACK",
    "VERIFY_HELPFUL_DELTA",
    "VERIFY_NO_HIT_DELTA",
    "_json_loads",
    "_pct",
    "_kb_ab_runs",
    "_latest_ab_run",
    "_same",
    "_window_metrics",
    "_verify",
    "_application_out",
]
