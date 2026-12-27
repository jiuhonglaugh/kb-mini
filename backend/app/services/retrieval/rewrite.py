"""检索前的问题改写（Query Rewrite）：把口语化 / 措辞与文档不一致的问题改写成检索友好的查询。

设计原则（与检索主流程解耦，失败一律静默回退原文）：
- 只增不减：原始问题始终参与召回，改写查询只是补充，不替换原文；
- 三档开关：off（关闭）/ fallback（低分兜底）/ always（总是改写）；
- 开关来源：API Token 级默认（api_tokens.query_rewrite）+ 单次请求 rewrite 参数覆盖；
- 改写结果做后校验：保留原文里的英文 / 数字 / 型号类关键词，改写丢词或重复直接丢弃；
- 未配置问答接口、调用失败、超时、返回为空时都按原文检索，绝不阻塞主流程。
"""
from __future__ import annotations

import json
import re
import time

from ... import llm, permissions, profiles, token_scope
from ...config import settings

_SYSTEM_PROMPT = (
    "你是检索查询改写助手。请把用户问题改写为 1~{n} 条更适合知识库语义检索的查询。要求：\n"
    "1) 保留原问题中的专有名词、产品名、型号、错误码、编号、数字、英文缩写，原样保留不得翻译或删除；\n"
    "2) 去掉口语化表达，补全同义说法，每条查询从不同角度表达同一意图；\n"
    "3) 不要回答问题，不要解释原因，不要编造原问题没有的信息；\n"
    "4) 只输出 JSON 字符串数组，例如 [\"查询1\",\"查询2\"]。"
)

_MAX_QUERY_LEN = 120


def resolve_mode(rewrite=None, allow: bool = True) -> tuple[str, str]:
    """解析本次检索的问题改写档位，返回 (mode, source)。

    rewrite 为单次请求参数（bool 或 off/fallback/always 字符串）：传了以它为准（source=param）；
    未传时沿用当前 API Token 的设置（source=token）；网页端无 Token 时默认关闭（source=web）。
    allow=False（评测等内部调用）时强制关闭。
    """
    if not allow:
        return "off", ""
    if rewrite is not None:
        return token_scope.normalize_rewrite_mode(rewrite), "param"
    mode, token_name = token_scope.current_token_rewrite()
    if token_name:
        return (mode or "off"), "token"
    return "off", "web"


def _qa_cfg(user_id: int, kb_ids: list[int] | None, kb_id: int | None) -> tuple[dict | None, str]:
    """取可用的问答接口（团队默认 → 个人默认）；没有或未启用返回 (None, 原因码)。"""
    try:
        tid = permissions.common_team_id(kb_ids, kb_id)
        row = profiles.resolve_team_profile(tid, profiles.KIND_QA) if tid else None
        if row is None:
            row = profiles.resolve_profile(user_id, profiles.KIND_QA, None)
        cfg = profiles.to_qa_cfg(row)
    except Exception:  # noqa: BLE001 - 未配置接口时按「无可用 LLM」处理
        return None, "no_llm"
    if not cfg or not cfg.get("qa_enabled") or not str(cfg.get("qa_api_key") or "").strip():
        return None, "no_llm"
    return {
        "base_url": str(cfg.get("qa_base_url") or ""),
        "api_key": str(cfg.get("qa_api_key") or ""),
        "model": str(cfg.get("qa_model") or ""),
        "timeout": float(cfg.get("qa_timeout") or 60.0),
    }, ""


def _keeps_terms(query: str, variant: str) -> bool:
    """改写结果必须保留原文里的英文单词 / 型号 / 数字关键词，避免把精确命中改坏。"""
    terms = re.findall(r"[A-Za-z][A-Za-z0-9_.\-]{1,}|[0-9]+(?:\.[0-9]+)*", query or "")
    low = (variant or "").lower()
    for t in terms:
        if len(t) < 2:
            continue
        if t.lower() not in low:
            return False
    return True


def parse_variants(text: str, query: str) -> list[str]:
    """解析模型返回并做后校验：去重、去空、限长、保留关键词、最多 N 条。"""
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    arr = None
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            obj = obj.get("queries") or obj.get("variants") or obj.get("results") or []
        if isinstance(obj, list):
            arr = obj
    except Exception:  # noqa: BLE001 - 非 JSON 时退回按行解析
        m = re.search(r"\[.*\]", raw, re.S)
        if m:
            try:
                arr = json.loads(m.group(0))
            except Exception:  # noqa: BLE001
                arr = None
        if arr is None:
            arr = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not isinstance(arr, list):
        return []
    max_n = max(1, int(getattr(settings, "query_rewrite_max_variants", 3) or 3))
    orig = str(query or "").strip().lower()
    out: list[str] = []
    seen: set[str] = set()
    for v in arr:
        if not isinstance(v, str):
            continue
        s = re.sub(r"\s+", " ", v).strip().strip("\"'“”‘’，。.,;；")
        s = re.sub(r"^(?:[-*•]|\d+[.、)])\s*", "", s).strip()
        if not s or not s.lower() or s.lower() == orig:
            continue
        if len(s) > _MAX_QUERY_LEN or s.lower() in seen:
            continue
        if not _keeps_terms(query, s):
            continue
        seen.add(s.lower())
        out.append(s)
        if len(out) >= max_n:
            break
    return out


def generate_variants(
    user_id: int, query: str, kb_ids: list[int] | None = None, kb_id: int | None = None,
) -> dict:
    """调用问答 LLM 生成改写查询；任何失败都返回空列表 + 原因码，不抛异常。"""
    meta = {"variants": [], "model": "", "elapsed_ms": 0, "fallback_reason": ""}
    cfg, reason = _qa_cfg(user_id, kb_ids, kb_id)
    if cfg is None:
        meta["fallback_reason"] = reason or "no_llm"
        return meta
    meta["model"] = cfg["model"]
    max_n = max(1, int(getattr(settings, "query_rewrite_max_variants", 3) or 3))
    timeout = min(cfg["timeout"], float(getattr(settings, "query_rewrite_timeout", 15.0) or 15.0))
    t0 = time.perf_counter()
    try:
        reply = llm.chat_complete(
            cfg["base_url"], cfg["api_key"], cfg["model"],
            [
                {"role": "system", "content": _SYSTEM_PROMPT.format(n=max_n)},
                {"role": "user", "content": query},
            ],
            timeout=timeout,
            temperature=0.2,
            max_retries=0,
            backoff_base=0.2,
        )
    except Exception as e:  # noqa: BLE001 - 改写失败不影响检索
        meta["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        meta["fallback_reason"] = f"rewrite_failed: {str(e)[:80]}"
        return meta
    meta["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    variants = parse_variants(reply, query)
    if not variants:
        meta["fallback_reason"] = "rewrite_empty"
        return meta
    meta["variants"] = variants
    return meta


def rewrite_code(meta: dict | None) -> int:
    """审计列表用的摘要码：0=未改写 / 1=低分兜底改写生效 / 2=总是改写生效。"""
    m = meta or {}
    if not m.get("applied"):
        return 0
    return 1 if str(m.get("mode") or "") == "fallback" else 2
