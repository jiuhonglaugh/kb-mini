"""检索与召回：指纹校验、分组向量检索、重排序与片段权限收敛。"""
from __future__ import annotations

import time

from fastapi import HTTPException

from ... import auth, embedding, permissions, profiles, vectorstore
from ... import rerank as rerank_lib
from ...config import settings
from ..common import _embed_cfg
from ..kbs import check_all_kb_fingerprints, check_kb_fingerprint


def check_fingerprints(user_id: int, target_kbs: list[dict], embed_profile_id: int | None,
                       kb_id: int | None, doc_ids: list[int] | None, kb_ids: list[int] | None):
    """指纹校验：测试模式用所选接口，否则按各库绑定校验；返回测试模式下的 (cfg, row)。"""
    if embed_profile_id is None:
        multi = kb_ids is not None or kb_id is None or doc_ids is not None
        if multi:
            check_all_kb_fingerprints(user_id, target_kbs)
        else:
            check_kb_fingerprint(user_id, target_kbs[0]["id"])
        return None, None
    test_row = profiles.get_profile_by_id(profiles.KIND_EMBEDDING, int(embed_profile_id))
    if test_row is None or not profiles.can_use_profile(user_id, test_row):
        raise HTTPException(status_code=404, detail="指定的向量化接口不存在")
    test_cfg = _embed_cfg(user_id, test_row)
    info = embedding.ensure_info(test_cfg)
    for kb in target_kbs:
        if kb["embed_model"] != info.model or kb["embed_dim"] != info.dim:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"所选接口（{info.model}/{info.dim}维）与知识库"
                    f"「{kb['name']}」（{kb['embed_model']}/{kb['embed_dim']}维）不兼容，"
                    "请换成与该库同模型/维度的接口"
                ),
            )
    return test_cfg, test_row


def search_all(user_id: int, target_kbs: list[dict], query: str, candidate_k: int,
               threshold: float, hybrid: bool, doc_query: str, doc_ids: list[int] | None,
               kb_id: int | None, embed_profile_id: int | None, base_cfg: dict,
               test_cfg, test_row):
    """按 (profile id, 数据归属) 分组检索并合并排序，返回 (items, group_fps, embed_ms_acc)。"""
    groups: dict[tuple, list[int]] = {}
    for kb in target_kbs:
        groups.setdefault((kb.get("embed_profile_id"), int(kb["user_id"])), []).append(kb["id"])

    all_items: list[dict] = []
    group_fps: list[str] = []
    embed_ms_acc = 0
    for (pid, owner), group_kb_ids in groups.items():
        if embed_profile_id is not None:
            ecfg, prow = test_cfg, test_row
        elif pid is not None:
            prow = profiles.get_profile_by_id(profiles.KIND_EMBEDDING, int(pid))
            if prow is None:
                raise HTTPException(status_code=409, detail="知识库绑定的向量化接口已被删除")
            ecfg = _embed_cfg(user_id, prow)
        else:
            prow, ecfg = None, base_cfg
        info = embedding.ensure_info(ecfg)
        group_fps.append(f"{info.model}|{info.dim}")
        t_emb = time.perf_counter()
        qvec = embedding.embed_one(query, cfg=ecfg)
        embed_ms_acc += int((time.perf_counter() - t_emb) * 1000)
        sub = vectorstore.search(
            owner, kb_id, qvec, query,
            top_k=candidate_k, threshold=threshold, hybrid=hybrid, cfg=ecfg,
            doc_query=doc_query, kb_ids=group_kb_ids, doc_ids=doc_ids,
        )
        all_items.extend(sub["items"])

    # 合并：组内已按分数排序，跨组按分数统一排序后取候选池上限
    all_items.sort(key=lambda x: -x["score"])
    items = all_items[:candidate_k]
    # 记录粗排分与粗排位次；未重排时 score 即粗排分，与旧版输出保持一致
    for idx, it in enumerate(items):
        it["recall_score"] = it["score"]
        it["rerank_score"] = None
        it["recall_rank"] = idx + 1
        it["rerank_rank"] = None
    return items, group_fps, embed_ms_acc


def apply_rerank(user_id: int, items: list[dict], eff_top_k: int, rr_row, rr_meta: dict,
                 query: str, kb_min_score, record: bool, channel: str,
                 kb_id: int | None) -> list[dict]:
    """对候选执行重排序（熔断/异常 fail-open 回退粗排），原地更新 rr_meta 并返回最终 items。"""
    if rr_row is not None:
        # 候选数：进入精排判定的候选条数（候选仅 1 条时不调用接口，也如实回显）
        rr_meta["candidates"] = len(items)

    if rr_row is not None and len(items) > 1:
        rr_pid = int(rr_row["id"])
        cfg_rr = profiles.to_rerank_cfg(rr_row)
        max_chars = max(50, int(getattr(settings, "rerank_max_doc_chars", 1200) or 1200))
        docs = [str(it.get("content") or "")[:max_chars] for it in items]
        rr_meta["candidates"] = len(docs)
        if rerank_lib.circuit_open(rr_pid):
            items = items[:eff_top_k]
            rr_meta["fallback_reason"] = "circuit_open"
        else:
            t0 = time.perf_counter()
            try:
                ranked = rerank_lib.rerank_documents(cfg_rr, query, docs, top_n=len(docs))
                rerank_lib.note_success(rr_pid)
                raw: dict[int, float] = {}
                for pair in (ranked or []):
                    try:
                        idx, sc = int(pair[0]), float(pair[1])
                    except (TypeError, ValueError, IndexError):
                        continue
                    if 0 <= idx < len(items):
                        raw[idx] = sc
                if not raw:
                    raise rerank_lib.RerankError("重排序结果为空")
                norm = rerank_lib.normalize_scores(raw)
                ranked_idx = sorted(raw.keys(), key=lambda i: (-raw[i], i))
                rest_idx = [i for i in range(len(items)) if i not in raw]
                for i in ranked_idx:
                    items[i]["rerank_score"] = raw[i]
                    items[i]["score"] = round(float(norm[i]), 6)
                new_items = [items[i] for i in (ranked_idx + rest_idx)]
                min_score = kb_min_score if kb_min_score is not None else float(getattr(settings, "rerank_min_score", 0.0) or 0.0)
                if min_score > 0:
                    new_items = [it for it in new_items if float(it.get("score") or 0) >= min_score]
                items = new_items[:eff_top_k]
                for idx, it in enumerate(items):
                    it["rerank_rank"] = idx + 1
                rr_meta.update(
                    applied=True, profile_id=rr_pid,
                    profile_name=str(rr_row["name"] or ""),
                    model=str(rr_row["model"] or ""),
                    elapsed_ms=int((time.perf_counter() - t0) * 1000),
                )
            except rerank_lib.RerankError as e:
                # fail-open：回退粗排顺序与粗排分（score 仍是 recall_score）
                rerank_lib.note_failure(rr_pid)
                items = items[:eff_top_k]
                rr_meta["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
                rr_meta["fallback_reason"] = str(e)[:120]
                if record:
                    auth.audit(
                        user_id, channel, "rerank_fallback",
                        f"kb={kb_id} profile={rr_pid} {str(e)[:80]}",
                        status="warn",
                    )
    else:
        items = items[:eff_top_k]
    return items


def clip_snippet_acl(items: list[dict], user_id: int) -> None:
    """snippet 档：只返回截断片段与出处文件名，不泄露全文。"""
    read_docs = set(permissions.effective_doc_ids(user_id, "read"))
    for it in items:
        if int(it["doc_id"]) not in read_docs:
            content = str(it.get("content") or "")
            it["content"] = content[:120] + ("…" if len(content) > 120 else "") + "（仅允许检索片段，无全文权限）"
