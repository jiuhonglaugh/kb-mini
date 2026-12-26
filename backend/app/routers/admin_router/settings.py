"""按用户设置：个人配置读写、模型探测与连接测试（任何登录用户可操作，作用于自己的配置）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, llm, settings_store
from ...schemas import LLMModelsIn, LLMTestIn
from .common import _resolve_key

router = APIRouter()


@router.get("/settings")
def get_settings(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "get_settings")
    # scope=personal：按账号独立保存，仅对当前用户生效
    return {**settings_store.get_all(user["id"]), "scope": "personal"}


@router.put("/settings")
def update_settings(patch: dict, user=Depends(auth.current_user)):
    try:
        result = settings_store.update(user["id"], patch)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth.audit(user["id"], "web", "update_settings", "")
    return {**result, "scope": "personal"}


@router.get("/settings/mismatch")
def settings_mismatch(user=Depends(auth.current_user)):
    """返回因接口变更需要重建索引的知识库数（index_status != ready）。"""
    from ...database import get_db
    with get_db() as conn:
        n = conn.execute(
            "SELECT COUNT(*) FROM knowledge_bases WHERE user_id=? AND index_status!='ready'",
            (user["id"],),
        ).fetchone()[0]
    return {"mismatch_count": int(n)}


@router.post("/llm/models")
def llm_models(payload: LLMModelsIn, user=Depends(auth.current_user)):
    """探测问答接口地址下的模型列表；失败返回 ok=false 让前端回退到手动填写。"""
    cfg = settings_store.effective(user["id"])
    base_url = (payload.base_url or cfg["qa_base_url"]).strip()
    key = _resolve_key(payload.api_key, cfg["qa_api_key"])
    if not base_url:
        return {"ok": False, "models": [], "error": "请先填写接口地址"}
    try:
        models = llm.list_models(base_url, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}


@router.post("/embedding/models")
def embedding_models(payload: LLMModelsIn, user=Depends(auth.current_user)):
    """探测向量化接口地址下的模型列表；失败返回 ok=false 让前端回退到手动填写。"""
    cfg = settings_store.effective(user["id"])
    base_url = (payload.base_url or cfg["embedding_base_url"]).strip()
    key = _resolve_key(payload.api_key, cfg["embedding_api_key"])
    if not base_url:
        return {"ok": False, "models": [], "error": "请先填写接口地址"}
    try:
        models = llm.list_models(base_url, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}


@router.post("/embedding/test")
def embedding_test(payload: LLMTestIn, user=Depends(auth.current_user)):
    """用当前（可能是未保存的）向量化配置发一条短文本，验证可用性。"""
    cfg = settings_store.effective(user["id"])
    base_url = (payload.base_url or cfg["embedding_base_url"]).strip()
    model = (payload.model or cfg["embedding_model"]).strip()
    key = _resolve_key(payload.api_key, cfg["embedding_api_key"])
    if not base_url:
        return {"ok": False, "message": "请先填写接口地址"}
    ok, message = llm.test_embedding(base_url, key, model, timeout=20.0)
    auth.audit(user["id"], "web", "test_embedding", f"model={model} ok={ok}")
    return {"ok": ok, "message": message}


@router.post("/llm/test")
def llm_test(payload: LLMTestIn, user=Depends(auth.current_user)):
    """用当前（可能是未保存的）问答配置发一条短对话，验证可用性。"""
    cfg = settings_store.effective(user["id"])
    base_url = (payload.base_url or cfg["qa_base_url"]).strip()
    model = (payload.model or cfg["qa_model"]).strip()
    key = _resolve_key(payload.api_key, cfg["qa_api_key"])
    if not base_url or not model or not key:
        return {"ok": False, "message": "请先填写接口地址、模型名称与 API Key"}
    ok, message = llm.test_connection(base_url, key, model, timeout=20.0)
    auth.audit(user["id"], "web", "test_llm", f"model={model} ok={ok}")
    return {"ok": ok, "message": message}
