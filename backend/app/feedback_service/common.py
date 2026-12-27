"""反馈服务共用：原因字典与上限常量、时间/分页等小工具、归因计算、原因标签与输出序列化。"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException

from ..config import settings


REASONS: dict[str, str] = {
    "not_found": "没找到相关内容",
    "wrong_answer": "回答不准确 / 答非所问",
    "incomplete": "回答不完整，漏了要点",
    "irrelevant_source": "引用的来源不相关",
    "outdated": "内容已过时",
    "unclear": "表达不清 / 格式差",
    "out_of_scope": "问题超出知识库覆盖范围（库里本来就没有，非召回缺陷）",
    "other": "其他",
}
# Agent 模型自动回传推荐使用的原因（校验仍走 REASONS 全量字典）
MODEL_REASONS: tuple[str, ...] = (
    "not_found", "irrelevant_source", "incomplete", "wrong_answer", "out_of_scope", "other",
)
# 非质量差评：仅用于记录「库里本来就没有」，不计入差评率、工作台待处理与调参建议
NON_QUALITY_REASONS: frozenset[str] = frozenset({"out_of_scope"})
MAX_COMMENT = 500
MAX_ANSWER = 4000
MAX_REASON_ITEMS = 8
CAUSES = ("no_hit", "low_score", "normal")


# ---------------------------------------------------------------- 通用小工具
def _last_days(n: int) -> list[str]:
    today = date.today()
    return [(today - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def _in_clause(column: str, ids: list[int]) -> tuple[str, list[int]]:
    if not ids:
        return "0", []
    marks = ",".join("?" for _ in ids)
    return f"{column} IN ({marks})", list(ids)


def _clamp_days(days: Any, default: int = 14) -> int:
    try:
        d = int(days if days is not None else default)
    except (TypeError, ValueError):
        d = default
    return max(7, min(d, 90))


def _low_line(rerank: bool) -> float:
    return float(
        getattr(settings, "rerank_low_score", 0.45) if rerank
        else getattr(settings, "recall_low_score", 0.45)
    )


def compute_cause(items: list[dict], hit: bool, rerank: bool) -> tuple[str, float, str]:
    """返回 (cause, top_score, doc_names)。cause: no_hit / low_score / normal。"""
    if not hit or not items:
        return "no_hit", 0.0, ""
    top = 0.0
    names: list[str] = []
    for it in items:
        try:
            top = max(top, float(it.get("score") or 0))
        except (TypeError, ValueError):
            pass
        name = str(it.get("filename") or "")
        if name and name not in names and len(names) < 5:
            names.append(name)
    cause = "low_score" if top < _low_line(rerank) else "normal"
    return cause, round(top, 4), "、".join(names)


# ---------------------------------------------------------------- 原因标签
def normalize_reasons(raw: Any) -> list[str]:
    """逗号/中文逗号/分号/空白分隔，或字符串列表；未知 code 抛 400。"""
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = re.split(r"[,，;；\s]+", str(raw or ""))
    out: list[str] = []
    for p in parts:
        code = p.strip()
        if not code:
            continue
        if code not in REASONS:
            raise HTTPException(status_code=400, detail=f"原因标签无效：{code}")
        if code not in out:
            out.append(code)
    if len(out) > MAX_REASON_ITEMS:
        raise HTTPException(status_code=400, detail="原因标签过多")
    return out


def reason_codes(stored: str | None) -> list[str]:
    return [c for c in str(stored or "").split(",") if c in REASONS]


def reason_labels(codes: list[str]) -> list[str]:
    return [REASONS.get(c, c) for c in codes]


def is_out_of_scope(row: dict) -> bool:
    """该反馈是否只表示「问题超出知识库覆盖范围」，不属于检索质量差评。"""
    codes = reason_codes(row.get("reason"))
    return bool(codes) and all(c in NON_QUALITY_REASONS for c in codes)


def is_suspected_misjudge(row: dict) -> bool:
    """库外反馈是否疑似误判：被判为库外，但该次检索其实召回了片段或文档名。

    库里本来没有的内容通常 hit=false；只要命中过片段（说明库里确实有相近内容），
    就有「把库内问题误判为库外」的嫌疑，需要在「库外待复核」里人工确认。
    """
    if not is_out_of_scope(row):
        return False
    return bool(int(row.get("hit") or 0) or str(row.get("doc_names") or "").strip())


def suspect_reason(row: dict) -> str:
    """疑似误判的依据说明（给复核者看，非疑似返回空串）。"""
    if not is_suspected_misjudge(row):
        return ""
    parts: list[str] = []
    if int(row.get("hit") or 0):
        parts.append(f"本次检索有命中，最高分 {float(row.get('top_score') or 0):.2f}")
    names = str(row.get("doc_names") or "").strip()
    if names:
        parts.append(f"命中文档：{names}")
    return "；".join(parts)


# SQL 片段：排除「仅库外问题」的反馈（与 is_out_of_scope 同口径，供调参等 SQL 聚合复用）。
# 仅当 reason 非空且去掉 out_of_scope 后没有其它有效原因时才排除；带其它原因的混合反馈仍按差评统计。
NOT_OUT_OF_SCOPE_SQL = (
    "(COALESCE(reason,'')='' OR TRIM(REPLACE(REPLACE(COALESCE(reason,''),'out_of_scope',''),',','')) <> '')"
)


def reasons_catalog() -> list[dict]:
    return [{"code": k, "label": v} for k, v in REASONS.items()]


def _validate_payload(payload: dict) -> tuple[int, str, str]:
    try:
        rating = int(payload.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if rating not in (1, -1):
        raise HTTPException(status_code=400, detail="rating 仅支持 1（有帮助）或 -1（没帮助）")
    codes: list[str] = []
    if rating == -1:
        codes = normalize_reasons(payload.get("reason"))
        if not codes:
            raise HTTPException(status_code=400, detail="请至少选择一个没帮助的原因")
    comment = str(payload.get("comment") or "").strip()
    if len(comment) > MAX_COMMENT:
        raise HTTPException(status_code=400, detail=f"备注最多 {MAX_COMMENT} 字")
    return rating, ",".join(codes), comment


def _feedback_out(row: dict) -> dict:
    codes = reason_codes(row.get("reason"))
    return {
        "id": int(row["id"]),
        "qa_id": int(row["qa_id"] or 0),
        "interaction_id": int(row.get("interaction_id") or 0),
        "channel": row.get("channel") or "web",
        "source": row.get("source") or "user",
        "user_id": int(row["user_id"]),
        "kb_id": int(row["kb_id"] or 0),
        "query": row.get("query") or "",
        "rating": int(row["rating"]),
        "reason": codes,
        "reason_labels": reason_labels(codes),
        "out_of_scope": is_out_of_scope(row),
        "suspected": is_suspected_misjudge(row),
        "suspect_reason": suspect_reason(row),
        "comment": row.get("comment") or "",
        "cause": row.get("cause") or "",
        "hit": bool(int(row.get("hit") or 0)),
        "top_score": float(row.get("top_score") or 0),
        "rerank": int(row.get("rerank") or 0),
        "doc_names": row.get("doc_names") or "",
        "handled": bool(int(row.get("handled") or 0)),
        "handled_by": int(row.get("handled_by") or 0),
        "handled_at": row.get("handled_at"),
        "linked_case_id": int(row.get("linked_case_id") or 0),
        "created_at": row.get("created_at") or "",
        "updated_at": row.get("updated_at") or "",
    }
