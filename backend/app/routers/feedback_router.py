"""用户反馈闭环与调参建议路由。

- 反馈采集：网页测试问答/历史详情（qa_id）；MCP 模型自动回传走 mcp_server.submit_feedback；
- 统计与工作台：/api/feedback/summary、/api/feedback（空间范围沿用 Dashboard 口径）；
- 调参建议：/api/tuning（空间内总览）、/api/kbs/{id}/tuning（单库）、.../tuning/apply（一键应用）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .. import auth, feedback_service, tuning_service

router = APIRouter(prefix="/api", tags=["feedback"])


# ---------- 反馈采集（网页人工：测试问答 / 历史详情）----------
@router.post("/qa-history/{qa_id}/feedback")
def submit_feedback(qa_id: int, payload: dict, user=Depends(auth.current_user)):
    return feedback_service.submit_feedback(qa_id, payload or {}, user)


@router.delete("/qa-history/{qa_id}/feedback")
def withdraw_feedback(qa_id: int, user=Depends(auth.current_user)):
    feedback_service.withdraw_feedback(qa_id, user)
    return {"ok": True, "message": "已撤回"}


@router.post("/feedback/interactions/{interaction_id}")
def submit_interaction_feedback(interaction_id: int, payload: dict, user=Depends(auth.current_user)):
    """外部渠道检索交互的反馈入口（REST）。

    MCP 模型自动回传走 mcp_server.submit_feedback 工具；此端子供 REST / 脚本调用：
    Token 调用（rest 渠道）默认 source=model，网页会话默认 source=user；可在 body 里显式传 source。
    """
    payload = payload or {}
    ch = auth.effective_channel("rest")
    source = str(payload.get("source") or ("user" if ch == "web" else "model")).strip()
    if source not in ("model", "user"):
        raise HTTPException(status_code=400, detail="source 仅支持 model / user")
    return feedback_service.submit_interaction_feedback(
        interaction_id, payload, user, channel=ch, source=source,
    )


# ---------- 统计与工作台 ----------
@router.get("/feedback/reasons")
def reasons_catalog(user=Depends(auth.current_user)):
    """原因标签字典（前端 chips 与后端校验保持同一来源）。"""
    return {"items": feedback_service.reasons_catalog(), "model_reasons": list(feedback_service.MODEL_REASONS)}


@router.get("/feedback/summary")
def feedback_summary(days: int = 14, scope: str | None = None, kb_id: int | None = None,
                     user=Depends(auth.current_user)):
    """反馈概览汇总：有帮助率、好评/差评、待处理差评、差评归因与按原因/知识库/轨道分布、每日趋势。

    out_of_scope（纯库外记录条数）与 out_of_scope_suspect（其中「检索有命中却判库外」的疑似误判条数）
    只做观测，不计入 total / down / helpful_rate / 调参统计。
    """
    return feedback_service.summary(user, scope, days, kb_id)


@router.get("/feedback")
def list_feedback(
    rating: str = "all", handled: str = "all", cause: str = "all",
    kb_id: str | None = None, reason: str | None = None, keyword: str | None = None,
    suspected: str | None = None,
    days: int = 30, page: int = 1, page_size: int = 20, scope: str | None = None,
    user=Depends(auth.current_user),
):
    """差评工作台列表（分页）：按 rating / handled / cause / kb_id / reason / keyword 筛选。

    纯 out_of_scope 的库外记录默认不返回；传 reason=out_of_scope 可看全部库外记录（疑似误判排最前），
    传 suspected=1 只返回「本次检索有命中却判库外」的疑似误判记录。每条带 suspected / suspect_reason。
    """
    return feedback_service.list_feedback(
        user, scope=scope, rating=rating, handled=handled, cause=cause, kb_id=kb_id,
        reason=reason, keyword=keyword, suspected=suspected, days=days, page=page, page_size=page_size,
    )


@router.post("/feedback/{feedback_id}/handled")
def set_feedback_handled(feedback_id: int, payload: dict, user=Depends(auth.current_user)):
    handled = bool((payload or {}).get("handled", True))
    return {"ok": True, "feedback": feedback_service.set_handled(feedback_id, handled, user)}


@router.post("/feedback/{feedback_id}/reclassify")
def reclassify_feedback(feedback_id: int, payload: dict, user=Depends(auth.current_user)):
    """人工改判反馈的评分/原因（修正模型误判，如把误判为库外的差评改回 not_found）。"""
    return {"ok": True, "feedback": feedback_service.reclassify_feedback(feedback_id, payload, user)}


# ---------- 调参建议 ----------
@router.get("/tuning")
def tuning_overview(scope: str | None = None, days: int | None = None,
                    user=Depends(auth.current_user)):
    return tuning_service.overview(user, scope, days)


@router.get("/kbs/{kb_id}/tuning")
def kb_tuning(kb_id: int, days: int | None = None, user=Depends(auth.current_user)):
    return tuning_service.suggestions(user, kb_id, days)


@router.post("/kbs/{kb_id}/tuning/apply")
def kb_tuning_apply(kb_id: int, payload: dict, user=Depends(auth.current_user)):
    return tuning_service.apply(user, kb_id, payload)


# ---------- 调参应用记录与效果验证（闭环） ----------
@router.get("/tuning/applications")
def tuning_applications(kb_id: int | None = None, scope: str | None = None, limit: int = 30,
                        user=Depends(auth.current_user)):
    """调参应用记录 + 应用前后各 14 天的效果对比（不传 kb_id 按空间范围列出各库记录）。"""
    return tuning_service.applications(user, kb_id=kb_id, scope=scope, limit=limit)


@router.post("/tuning/applications/{application_id}/revert")
def tuning_application_revert(application_id: int, user=Depends(auth.current_user)):
    """撤销一次调参应用：仅当当前配置仍是应用后的快照时恢复为应用前配置。"""
    return tuning_service.revert_application(user, application_id)
