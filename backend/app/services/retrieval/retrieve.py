"""检索与召回：主入口（权限收敛、参数解析、检索/重排编排与留痕）。"""
from __future__ import annotations

import json
import time

from fastapi import HTTPException

from ... import auth, params, profiles, token_scope
from ...config import settings
from ...database import get_db
from ..common import _cfg, _target_kb_rows
from .common import _recall_snapshot, _record_interaction, recall_metrics
from .images import expand_image_items
from .rewrite import generate_variants, resolve_mode as resolve_rewrite_mode, rewrite_code
from .search import apply_rerank, check_fingerprints, clip_snippet_acl, search_all


def retrieve(
    user_id: int,
    kb_id: int | None,
    query: str,
    top_k: int | None = None,
    threshold: float | None = None,
    hybrid: bool | None = None,
    save: bool = True,
    channel: str = "web",
    doc_query: str = "",
    kb_ids: list[int] | None = None,
    doc_ids: list[int] | None = None,
    embed_profile_id: int | None = None,
    rerank: bool | None = None,
    rerank_profile_id: int | None = None,
    record: bool = True,
    rewrite=None,
) -> dict:
    """检索。kb_ids/doc_ids 限定范围；按向量化接口分组检索后合并结果。

    embed_profile_id 用于测试问答里临时指定接口；未指定时每个库用自己绑定的接口。
    rerank：None=按用户设置自动（有可用接口则重排）；False=不重排；True=强制重排（无接口报 400）。
    rerank_profile_id：显式指定重排序接口（须本人可用）。
    record：False 时不写历史与审计（批量评测内部调用，避免污染真实使用记录）。
    rewrite：问题改写覆盖（None=沿用 API Token 设置；True/"always" 总是改写；
             False/"off" 关闭；"fallback" 低分兜底）。改写结果仅作补充召回，原始问题始终参与。
    """
    base_cfg = _cfg(user_id)
    t_start = time.perf_counter()
    eff_channel = auth.effective_channel(channel)
    target_kbs = _target_kb_rows(user_id, kb_id, kb_ids)
    # 生效参数统一由 params.resolve 解析（请求 > 库级 > 个人设置 > 系统参数 > .env 默认）
    prm = params.resolve(
        user_id, top_k=top_k, threshold=threshold, hybrid=hybrid, rerank=rerank, cfg=base_cfg,
        kb_rows=target_kbs,
    )
    eff_top_k = prm["top_k"]
    threshold = prm["threshold"]
    hybrid = prm["hybrid"]
    rr_meta: dict = {
        "enabled": False, "applied": False, "profile_id": 0, "profile_name": "",
        "model": "", "candidates": 0, "elapsed_ms": 0, "fallback_reason": "", "source": "",
    }
    # 问题改写档位：单次请求参数 > 当前 Token 设置；评测等 record=False 调用强制关闭
    rw_mode, rw_source = resolve_rewrite_mode(rewrite, allow=bool(record))
    _rw_mode_token, _rw_token_name = token_scope.current_token_rewrite()
    rw_meta: dict = {
        "enabled": rw_mode != "off", "applied": False, "mode": rw_mode, "source": rw_source,
        "token_name": _rw_token_name if rw_source == "token" else "",
        "model": "", "elapsed_ms": 0, "fallback_reason": "", "variants": [],
    }
    rewrite_queries: list[str] = []
    embed_ms_acc = 0

    # token 权限：把范围收敛成 doc_ids 白名单。若受限且交集为空，必须短路成
    # 空结果——绝不能把空列表传给 vectorstore（那里空 doc_ids = 检索全部）。
    restricted, scoped_ids = token_scope.scoped_doc_ids(user_id, doc_ids)
    if restricted and not scoped_ids:
        auth.audit(
            user_id, token_scope.current_channel(), "access_denied",
            f"retrieve kb={kb_id} q={query[:60]}", status="denied",
        )
        # 必须保持与 RetrieveOut 一致的完整结构，否则 REST 响应模型校验会 500。
        # 关键：显式带 reason=no_permission，让 MCP 客户端/agent 能区分「无权访问」
        # 与「库里没匹配」——否则两者都是 hit=false + 空 items，agent 会误判成接口故障。
        msg = (
            "当前 API Token 未授权任何文档，无法检索。请在 Token 管理中为该 Token 勾选可访问的文档后重试。"
            if token_scope.current_scope() is not None
            else "当前账号没有可访问的文档，请联系知识库创建者或管理员授权。"
        )
        return {
            "query": query, "hit": False, "items": [], "model_fingerprint": "none",
            "reason": "no_permission", "message": msg, "rerank": rr_meta,
            "rewrite": rw_meta, "rewritten_queries": rewrite_queries,
            "interaction_id": None,
        }
    if restricted:
        doc_ids = scoped_ids
        # 目标库收敛到含授权文档的那些
        allowed_kbs = token_scope.scoped_kb_ids(user_id, [k["id"] for k in target_kbs]) or []
        target_kbs = [k for k in target_kbs if k["id"] in allowed_kbs]

    # 解析重排序接口：显式指定 -> 知识库绑定 -> 同团队默认 -> 个人默认 -> None
    kb_rr_pid, kb_mult, kb_min_score = prm["kb_rerank_profile_id"], prm["kb_rerank_multiplier"], prm["kb_rerank_min_score"]
    rr_row = None
    team_id = None
    if prm["rerank_enabled"]:
        all_team = bool(target_kbs) and all(k.get("team_id") is not None for k in target_kbs)
        team_id = int(target_kbs[0]["team_id"]) if all_team else None
        if all_team and len({int(k["team_id"]) for k in target_kbs}) > 1:
            team_id = None
        rr_row = profiles.resolve_rerank_profile(user_id, team_id, rerank_profile_id, kb_rr_pid)
    if rerank is True and rr_row is None:
        raise HTTPException(status_code=400, detail="未配置可用的重排序接口，请先在系统设置中添加")
    if rr_row is not None:
        rr_meta["enabled"] = True
        rr_meta["source"] = (
            "explicit" if rerank_profile_id is not None
            else "kb" if kb_rr_pid is not None and int(rr_row["id"]) == kb_rr_pid
            else "team" if (team_id and rr_row["scope"] == "team")
            else "user"
        )

    # 候选池：启用重排序时扩大粗排召回数，库级覆盖优先于全局默认
    candidate_k = eff_top_k
    if rr_row is not None:
        mult = kb_mult if kb_mult is not None else max(1, int(getattr(settings, "rerank_candidate_multiplier", 3) or 3))
        lo = max(1, int(getattr(settings, "rerank_min_candidates", 10) or 10))
        hi = max(lo, int(getattr(settings, "rerank_max_candidates", 50) or 50))
        candidate_k = min(max(eff_top_k * mult, lo), hi)
        candidate_k = max(candidate_k, eff_top_k)
        rr_meta["candidates"] = 0

    if not target_kbs:
        result = {"hit": False, "items": []}
        fp = "none"
    else:
        test_cfg, test_row = check_fingerprints(
            user_id, target_kbs, embed_profile_id, kb_id, doc_ids, kb_ids,
        )
        items, group_fps, embed_ms_acc = search_all(
            user_id, target_kbs, query, candidate_k, threshold, hybrid, doc_query,
            doc_ids, kb_id, embed_profile_id, base_cfg, test_cfg, test_row,
        )
        # 问题改写：always 直接改写；fallback 仅在无命中或最高分低于低分线时触发。
        # 改写结果只做「补充召回」：原始问题始终参与，合并时同一 chunk 取最高分。
        need_rewrite = rw_mode == "always"
        if rw_mode == "fallback":
            low_line = (
                float(getattr(settings, "query_rewrite_low_score", 0.0) or 0.0)
                or float(getattr(settings, "recall_low_score", 0.45) or 0.45)
            )
            top0 = max((float(it.get("score") or 0) for it in items), default=0.0)
            if not items or top0 < low_line:
                need_rewrite = True
            else:
                rw_meta["fallback_reason"] = "not_low"
        if need_rewrite:
            rw = generate_variants(user_id, query, kb_ids, kb_id)
            rw_meta["model"] = rw["model"]
            rw_meta["elapsed_ms"] = rw["elapsed_ms"]
            rw_meta["fallback_reason"] = rw["fallback_reason"]
            if rw["variants"]:
                vresults: list[tuple[str, list[dict]]] = []
                for vq in rw["variants"]:
                    try:
                        v_items, _vfps, v_emb = search_all(
                            user_id, target_kbs, vq, candidate_k, threshold, hybrid, doc_query,
                            doc_ids, kb_id, embed_profile_id, base_cfg, test_cfg, test_row,
                        )
                    except Exception as e:  # noqa: BLE001 - 改写分支失败不影响原始召回结果
                        rw_meta["fallback_reason"] = f"variant_search_failed: {str(e)[:80]}"
                        break
                    embed_ms_acc += v_emb
                    vresults.append((vq, v_items))
                    rw_meta["variants"].append({
                        "query": vq, "hit_count": len(v_items),
                        "top_score": max((float(x.get("score") or 0) for x in v_items), default=0.0),
                    })
                if vresults:
                    for it in items:
                        it["matched_query"] = ""
                    merged: dict[int, dict] = {int(it["chunk_id"]): it for it in items}
                    for vq, v_items in vresults:
                        for vit in v_items:
                            key = int(vit["chunk_id"])
                            old = merged.get(key)
                            if old is None or float(vit.get("score") or 0) > float(old.get("score") or 0):
                                vit["matched_query"] = vq
                                merged[key] = vit
                    items = sorted(merged.values(), key=lambda x: -float(x.get("score") or 0))[:candidate_k]
                    for idx, it in enumerate(items):
                        it["recall_score"] = it["score"]
                        it["rerank_score"] = None
                        it["recall_rank"] = idx + 1
                        it["rerank_rank"] = None
                    rw_meta["applied"] = True
                    rewrite_queries = [x["query"] for x in rw_meta["variants"]]
        items = apply_rerank(
            user_id, items, eff_top_k, rr_row, rr_meta, query, kb_min_score,
            record, channel, kb_id,
        )
        # 图片块还原：召回/重排在「图内文字子块」上打分，返回前按图拼回整图文字（同图多段去重）
        items = expand_image_items(user_id, items)
        clip_snippet_acl(items, user_id)
        result = {"hit": bool(items), "items": items}
        fp = group_fps[0] if len(group_fps) == 1 else f"multi:{len(group_fps)}"

    if record and save and eff_channel == "web":
        with get_db() as conn:
            conn.execute(
                """INSERT INTO retrieval_tests
                   (user_id, kb_id, query, top_k, threshold, hybrid, results_json,
                    channel, rerank, rerank_model)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id,
                    kb_id or 0,  # 0 表示跨库检索
                    query,
                    top_k or base_cfg["default_top_k"],
                    base_cfg["default_threshold"] if threshold is None else threshold,
                    1 if (base_cfg["enable_hybrid"] if hybrid is None else hybrid) else 0,
                    json.dumps(result["items"], ensure_ascii=False),
                    "web",
                    1 if rr_meta["applied"] else 0,
                    str(rr_meta["model"]) if rr_meta["applied"] else "",
                ),
            )
    metrics = recall_metrics(result["items"], kb_id, reranked=bool(rr_meta["applied"]))
    # 跨库检索（kb_id=0）若目标库全属同一团队，仍归属该团队维度，避免团队审计漏记录
    tids = {int(k["team_id"]) for k in target_kbs if k.get("team_id") is not None}
    audit_team_id = next(iter(tids)) if len(tids) == 1 else 0
    elapsed_ms = int((time.perf_counter() - t_start) * 1000)
    if record:
        auth.audit(
            user_id, eff_channel, "retrieve", f"kb={kb_id} doc={doc_query[:30]} q={query[:60]}",
            team_id=audit_team_id,
            snapshot=_recall_snapshot(query, result["items"], rr_meta, rw_meta), **metrics,
            rewrite=rewrite_code(rw_meta),
            elapsed_ms=elapsed_ms,
            embed_ms=embed_ms_acc,
            rerank_ms=int(rr_meta.get("elapsed_ms") or 0),
        )
    # 外部渠道（MCP / REST）：记录一次检索交互，返回 interaction_id 供 Agent 模型回传反馈
    interaction_id = None
    if record and eff_channel not in ("web", "eval"):
        interaction_id = _record_interaction(
            user_id, eff_channel, kb_id or 0, query,
            result["items"], result["hit"], bool(rr_meta["applied"]),
        )
    return {
        "query": query, "hit": result["hit"], "items": result["items"],
        "model_fingerprint": fp, "reason": "", "message": "", "rerank": rr_meta,
        "rewrite": rw_meta, "rewritten_queries": rewrite_queries,
        "interaction_id": interaction_id,
    }
