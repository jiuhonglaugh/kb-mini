"""调参服务共用：阈值／规则登记表常量与样本查询小工具。"""
from __future__ import annotations

import json
from typing import Any

# ---- 阈值常量（v1 经验值）----
LOW_RATIO_TRIGGER = 0.5        # 低分占比达到即视为召回偏弱
NO_HIT_RATE_TRIGGER = 0.15     # 未命中率达到即提示漏召回
MIN_CALLS_TRACK = 3            # 单轨至少 3 次命中检索才对该轨下结论
MIN_NO_HIT_CALLS = 2           # 判断「过滤线过高」至少 2 次未命中
MAX_MULTIPLIER = 5             # 建议候选池倍率上限
MIN_SCORE_STEP = 0.15          # 降低过滤线的步长
MIN_SCORE_RATIO = 0.8          # 升高过滤线 = rerank_low_score × 该比例
MIN_SCORE_CLEAR_BELOW = 0.05   # 降到这里及以下直接清空覆盖（-1）
REASON_SHARE_TRIGGER = 0.4     # 某原因占差评比例达到才触发对应规则
OUTDATED_SHARE_TRIGGER = 0.3   # 「内容已过时」占比阈值
AUDIT_SAMPLE_MIN = 10          # 无反馈时至少 10 次检索才出分数类建议
MAX_SUGGESTIONS = 8

# ---- 应用效果验证（闭环）----
VERIFY_WINDOW_DAYS = 14        # 应用前后各观察 N 天（实际按调用/反馈发生的时间实时回溯，不落库）
VERIFY_MIN_CALLS = 5           # 应用后至少 5 次检索/问答才下结论
VERIFY_MIN_FEEDBACK = 3        # 或应用后至少 3 条反馈才下结论
VERIFY_HELPFUL_DELTA = 0.08    # 有帮助率变化 ≥ 8 个百分点视为改善（≤ -8 个百分点视为变差）
VERIFY_NO_HIT_DELTA = 0.05     # 未命中率变化 ≥ 5 个百分点视为改善（反之为变差）
VERDICT_LABELS = {
    "observing": "观察中",
    "improved": "指标改善",
    "worse": "指标变差",
    "neutral": "无明显变化",
    "reverted": "已撤销",
}

ALLOWED_CHANGES = ("rerank_profile_id", "rerank_candidate_multiplier", "rerank_min_score")
SEV_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3}

# ---- 调参规则登记表（单一来源）----
# 实际触发逻辑在 suggestions.py；docs_gen_test.py 会校验代码里每次 add(code, severity, ...)
# 与此表一一对应（不多不少、默认级别一致）。新增/调整规则时同步改这里。
RULE_MODES = {
    "apply": "可一键应用",
    "link": "跳转指引",
    "manual": "人工处理",
    "hint": "仅提示",
}
RULES: list[dict] = [
    {"code": "TR", "name": "待重建索引", "severity": "info", "mode": "hint",
     "trigger": "知识库索引版本过期（存在待重建文档），先重建索引再看建议"},
    {"code": "T0", "name": "样本不足", "severity": "info", "mode": "hint",
     "trigger": "窗口内反馈样本 < tuning_min_samples（默认 3）且检索调用 < AUDIT_SAMPLE_MIN（10 次），只提示不出建议"},
    {"code": "T1", "name": "绑定重排", "severity": "high", "mode": "apply",
     "trigger": "未绑定重排，且未重排轨均分低于参考线或低分占比 ≥ LOW_RATIO_TRIGGER（0.5）；无可用重排接口时降级为跳转指引"},
    {"code": "T2", "name": "扩大重排候选池", "severity": "medium", "mode": "apply",
     "trigger": "已绑定重排、候选倍率 < MAX_MULTIPLIER（5），且「没找到」差评占比高或未命中率 ≥ NO_HIT_RATE_TRIGGER（0.15）；倍率 +2"},
    {"code": "T3A", "name": "降低精排过滤线", "severity": "medium", "mode": "apply",
     "trigger": "已设库级过滤线 > 0 且未命中较多（≥ MIN_NO_HIT_CALLS 次）；过滤线降 MIN_SCORE_STEP（0.15），≤ MIN_SCORE_CLEAR_BELOW（0.05）则清空库级覆盖"},
    {"code": "T3B", "name": "设置精排过滤线", "severity": "medium", "mode": "apply",
     "trigger": "库级过滤线为 0 且「来源不相关」类差评占比 ≥ REASON_SHARE_TRIGGER（0.4）；设为重排低分参考线 × MIN_SCORE_RATIO（0.8）"},
    {"code": "T4", "name": "评测对比指引", "severity": "info", "mode": "link",
     "trigger": "未找到 / 不完整类差评占比偏高或未命中率 ≥ NO_HIT_RATE_TRIGGER（0.15）；去「检索评测」对比 top_k、混合检索与重排"},
    {"code": "T5", "name": "检查切块设置", "severity": "info", "mode": "link",
     "trigger": "答案质量类差评（不完整 / 答非所问等）占比偏高；去知识库检查切块设置并重建索引"},
    {"code": "T6", "name": "更新过时文档", "severity": "medium", "mode": "manual",
     "trigger": "「内容已过时」类差评占比 ≥ OUTDATED_SHARE_TRIGGER（0.3）；点名涉及文档，建议用「更新内容」原地替换（保留 doc_id）"},
    {"code": "T7", "name": "重排无增益", "severity": "info", "mode": "apply",
     "trigger": "同库最新 A/B 评测 ΔMRR 与 ΔRecall 均 ≤ 0；建议清空库级重排绑定（回退自动解析）"},
    {"code": "T8", "name": "整体有帮助率偏低", "severity": "medium", "mode": "manual",
     "trigger": "有帮助率 < tuning_low_helpful_rate（默认 0.6）且反馈样本足够；汇总提示引导逐条处理差评后再调参"},
]


def _json_loads(raw: Any, default: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return default


def _pct(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{round(v * 100)}%"


def _kb_ab_runs(conn, kb_id: int, limit: int = 30) -> list[dict]:
    """与该库相关（数据集 kb_id / kb_ids 或本次 kb_scope 含该库）的 A/B 评测，按 run.id 倒序。"""
    rows = conn.execute(
        """SELECT r.*, d.kb_id AS ds_kb_id, d.kb_ids AS ds_kb_ids, d.name AS ds_name
           FROM eval_runs r JOIN eval_datasets d ON d.id=r.dataset_id
           WHERE r.mode='ab' ORDER BY r.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        scope = _json_loads(r["kb_scope"], [])
        try:
            scope_ids = [int(x) for x in scope]
        except (TypeError, ValueError):
            scope_ids = []
        ds_kbs = _json_loads(r["ds_kb_ids"], [])
        try:
            ds_ids = [int(x) for x in ds_kbs]
        except (TypeError, ValueError):
            ds_ids = []
        if kb_id in scope_ids or int(r["ds_kb_id"] or 0) == kb_id or kb_id in ds_ids:
            m = _json_loads(r["metrics_json"], {})
            delta = (m or {}).get("delta") or {}
            out.append({
                "run_id": int(r["id"]),
                "dataset_name": r["ds_name"] or "",
                "delta_mrr": round(float(delta.get("mrr") or 0), 4),
                "delta_recall": round(float(delta.get("recall_at_k") or 0), 4),
                "delta_elapsed_ms": int(delta.get("avg_elapsed_ms") or 0),
                "created_at": r["created_at"] or "",
            })
    return out


def _latest_ab_run(conn, kb_id: int) -> dict | None:
    """绑定该库的最新一次 A/B 评测。"""
    runs = _kb_ab_runs(conn, kb_id)
    return runs[0] if runs else None


def _same(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False
