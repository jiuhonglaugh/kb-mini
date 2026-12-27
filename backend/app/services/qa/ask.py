"""问答主流程：解析问答接口、检索召回、LLM 生成与问答历史轻量写入。"""
from __future__ import annotations

import json
import time

from fastapi import HTTPException

from ... import auth, params, permissions, profiles
from ...database import get_db
from ..common import _cfg
from ..retrieval import _recall_snapshot, recall_metrics, retrieve
from ..retrieval.rewrite import rewrite_code


def ask(user_id: int, kb_id: int | None, query: str, top_k=None, threshold=None, doc_query: str = "",
        kb_ids: list[int] | None = None, doc_ids: list[int] | None = None,
        embed_profile_id: int | None = None, qa_profile_id: int | None = None, channel: str = "web",
        rerank: bool | None = None, rerank_profile_id: int | None = None, rewrite=None) -> dict:
    cfg = _cfg(user_id)
    t0 = time.perf_counter()
    eff_channel = auth.effective_channel(channel)
    qa_row = None
    if qa_profile_id is not None:
        cand = profiles.get_profile_by_id(profiles.KIND_QA, int(qa_profile_id))
        if cand is not None and profiles.can_use_profile(user_id, cand):
            qa_row = cand
        else:
            raise HTTPException(status_code=404, detail="指定的问答接口不存在")
    if qa_row is None:
        # 团队知识库：优先团队默认问答接口（全队统一模型/账单）；无则回退个人默认接口
        tid = permissions.common_team_id(kb_ids, kb_id)
        if tid:
            qa_row = profiles.resolve_team_profile(tid, profiles.KIND_QA)
        if qa_row is None:
            qa_row = profiles.resolve_profile(user_id, profiles.KIND_QA, None)
    qa_cfg = profiles.to_qa_cfg(qa_row)
    if not qa_cfg["qa_enabled"] or not str(qa_cfg["qa_api_key"]).strip():
        raise HTTPException(status_code=403, detail="问答未启用：请先在系统设置中配置可用问答接口")
    t_r = time.perf_counter()
    r = retrieve(
        user_id, kb_id, query, top_k, threshold, save=False, channel=eff_channel,
        doc_query=doc_query, kb_ids=kb_ids, doc_ids=doc_ids,
        embed_profile_id=embed_profile_id,
        rerank=rerank, rerank_profile_id=rerank_profile_id, rewrite=rewrite,
    )
    retrieval_ms = int((time.perf_counter() - t_r) * 1000)
    rw_meta = r.get("rewrite") or {}
    rewritten_queries = list(r.get("rewritten_queries") or [])
    # 与 retrieve 同一套解析（避免历史里记的参数和实际检索用的值不一致）
    prm = params.resolve(user_id, top_k=top_k, threshold=threshold, cfg=cfg)
    tk, th = prm["top_k"], prm["threshold"]
    qa_model = qa_cfg["qa_model"]
    rr_meta = r.get("rerank") or {}
    ask_metrics = recall_metrics(r["items"], kb_id, reranked=bool(rr_meta.get("applied")))
    ask_team_id = permissions.common_team_id(kb_ids, kb_id)
    if not r["hit"]:
        answer = "知识库中未找到相关信息。"
        qa_id = None
        if eff_channel == "web":
            qa_id = _save_qa(user_id, kb_id or 0, query, answer, tk, th, [], r["items"], qa_model,
                             rr_meta.get("model") or "", applied=bool(rr_meta.get("applied")))
        auth.audit(user_id, eff_channel, "ask", f"kb={kb_id} q={query[:60]} hit=0",
                   team_id=ask_team_id, snapshot=_recall_snapshot(query, r["items"], rr_meta, rw_meta),
                   rewrite=rewrite_code(rw_meta),
                   elapsed_ms=int((time.perf_counter() - t0) * 1000),
                   retrieval_ms=retrieval_ms,
                   rerank_ms=int(rr_meta.get("elapsed_ms") or 0),
                   **ask_metrics)
        return {"answer": answer, "sources": [], "hit": False, "rerank": rr_meta,
                "rewrite": rw_meta, "rewritten_queries": rewritten_queries,
                "qa_id": qa_id, "interaction_id": r.get("interaction_id")}
    from ... import llm

    context = "\n\n".join(
        f"[{i+1}] 来源：{it['filename']}（第{it['chunk_index']+1}块）\n{it['content']}"
        for i, it in enumerate(r["items"])
    )
    prompt = (
        "请仅根据下面提供的资料回答用户问题。若资料中没有答案，明确说明“资料中未提及”，"
        "不要凭空编造。在答案中用 [编号] 标注引用来源。\n\n"
        f"资料：\n{context}\n\n用户问题：{query}"
    )
    usage: dict = {}
    llm_ms = 0
    try:
        t_l = time.perf_counter()
        answer = llm.chat_complete(
            qa_cfg["qa_base_url"],
            qa_cfg["qa_api_key"],
            qa_model,
            [{"role": "user", "content": prompt}],
            timeout=qa_cfg["qa_timeout"],
            temperature=0.2,
            usage_out=usage,
        )
        llm_ms = int((time.perf_counter() - t_l) * 1000)
    except llm.LLMError as e:
        # 429/限流已在 chat_complete 内做过退避重试，这里给出可操作的提示
        raise HTTPException(status_code=502, detail=f"问答服务调用失败：{e}")
    qa_id = None
    if eff_channel == "web":
        qa_id = _save_qa(user_id, kb_id or 0, query, answer, tk, th, r["items"], r["items"], qa_model,
                         rr_meta.get("model") or "", applied=bool(rr_meta.get("applied")))
    auth.audit(user_id, eff_channel, "ask", f"kb={kb_id} q={query[:60]}",
               team_id=ask_team_id, snapshot=_recall_snapshot(query, r["items"], rr_meta, rw_meta),
               rewrite=rewrite_code(rw_meta),
               elapsed_ms=int((time.perf_counter() - t0) * 1000),
               retrieval_ms=retrieval_ms,
               rerank_ms=int(rr_meta.get("elapsed_ms") or 0),
               llm_ms=llm_ms,
               tokens_in=int(usage.get("prompt_tokens") or 0),
               tokens_out=int(usage.get("completion_tokens") or 0),
               **ask_metrics)
    return {"answer": answer, "sources": r["items"], "hit": True, "rerank": rr_meta,
            "rewrite": rw_meta, "rewritten_queries": rewritten_queries,
            "qa_id": qa_id, "interaction_id": r.get("interaction_id")}


def _save_qa(user_id, kb_id, query, answer, top_k, threshold, sources, all_items, model=None,
             rerank_model: str = "", applied: bool = False) -> int | None:
    """保存一条问答历史（仅测试问答页 web 渠道调用）；轻量写入，不阻塞主流程。

    applied / rerank_model：本次问答检索是否实际经过重排序及模型名，供历史页展示双分数与标记。
    返回新记录 id（失败返回 None），供前端立即对这次问答提交反馈。
    """
    try:
        with get_db() as conn:
            cur = conn.execute(
                """INSERT INTO qa_history
                   (user_id, kb_id, query, answer, top_k, threshold, model, sources_json,
                    channel, rerank, rerank_model)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id, kb_id, query, answer, top_k, threshold,
                    model or _cfg(user_id)["qa_model"],
                    json.dumps(all_items, ensure_ascii=False),
                    "web",
                    1 if applied else 0,
                    (rerank_model or "") if applied else "",
                ),
            )
            return int(cur.lastrowid) if cur.lastrowid else None
    except Exception:  # noqa: BLE001 - 历史写入失败不影响问答本身
        return None
