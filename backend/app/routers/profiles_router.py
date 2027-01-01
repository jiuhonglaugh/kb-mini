"""向量化 / 问答 / 重排 / OCR 接口的注册表路由（增改删查、设默认、测试、拉模型）。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from .. import auth, llm, ocr, profiles, rerank
from ..schemas import OkOut, ProfileIn, ProfileTestIn

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def _resolve_test_values(user_id: int, kind: str, payload: ProfileTestIn) -> tuple[str, str, str]:
    """测试用：优先用表单传入的（未保存）值，否则回退到指定/默认接口。"""
    if payload.profile_id:
        row = profiles.get_profile_raw(user_id, kind, payload.profile_id)
        if row is None:
            raise HTTPException(status_code=404, detail="接口不存在")
        base = payload.base_url or row["base_url"]
        model = payload.model or (row["model"] if "model" in row.keys() else "")
        key = payload.api_key
        if key is None or key == "" or "*" in key:
            key = row["api_key"]
        return str(base).strip(), str(model).strip(), str(key)

    # 未指定 id：用表单值，key 为空则取默认接口的 key
    base = str(payload.base_url or "").strip()
    model = str(payload.model or "").strip()
    key = payload.api_key
    if key is None or key == "" or "*" in key:
        dflt = profiles.default_profile(user_id, kind)
        key = dflt["api_key"] if dflt else ""
    if not base:
        raise HTTPException(status_code=400, detail="请先填写接口地址")
    return base, model, str(key)


# ---------- 向量化接口 ----------
@router.get("/embedding")
def list_embedding(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "list_profiles", "embedding")
    return profiles.list_profiles(user["id"], profiles.KIND_EMBEDDING)


@router.post("/embedding", status_code=201)
def create_embedding(payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.create_profile(user["id"], profiles.KIND_EMBEDDING, payload.model_dump())
    auth.audit(user["id"], "web", "profile_create", "embedding")
    return r


@router.put("/embedding/{pid}")
def update_embedding(pid: int, payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.update_profile(user["id"], profiles.KIND_EMBEDDING, pid, payload.model_dump())
    auth.audit(user["id"], "web", "profile_update", f"embedding:{pid}")
    return r


@router.delete("/embedding/{pid}", response_model=OkOut)
def delete_embedding(pid: int, user=Depends(auth.current_user)):
    profiles.delete_profile(user["id"], profiles.KIND_EMBEDDING, pid)
    auth.audit(user["id"], "web", "profile_delete", f"embedding:{pid}")
    return OkOut(message="已删除")


@router.post("/embedding/{pid}/default", response_model=OkOut)
def set_default_embedding(pid: int, user=Depends(auth.current_user)):
    profiles.update_profile(user["id"], profiles.KIND_EMBEDDING, pid, {"is_default": True})
    auth.audit(user["id"], "web", "profile_set_default", f"embedding:{pid}")
    return OkOut(message="已设为默认")


@router.post("/embedding/test")
def test_embedding(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, model, key = _resolve_test_values(user["id"], profiles.KIND_EMBEDDING, payload)
    ok, message = llm.test_embedding(base, key, model, timeout=20.0)
    auth.audit(user["id"], "web", "profile_test", f"embedding ok={ok}")
    return {"ok": ok, "message": message}


@router.post("/embedding/models")
def embedding_models(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, _model, key = _resolve_test_values(user["id"], profiles.KIND_EMBEDDING, payload)
    try:
        models = llm.list_models(base, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}


# ---------- 问答接口 ----------
@router.get("/qa")
def list_qa(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "list_profiles", "qa")
    return profiles.list_profiles(user["id"], profiles.KIND_QA)


@router.post("/qa", status_code=201)
def create_qa(payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.create_profile(user["id"], profiles.KIND_QA, payload.model_dump())
    auth.audit(user["id"], "web", "profile_create", "qa")
    return r


@router.put("/qa/{pid}")
def update_qa(pid: int, payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.update_profile(user["id"], profiles.KIND_QA, pid, payload.model_dump())
    auth.audit(user["id"], "web", "profile_update", f"qa:{pid}")
    return r


@router.delete("/qa/{pid}", response_model=OkOut)
def delete_qa(pid: int, user=Depends(auth.current_user)):
    profiles.delete_profile(user["id"], profiles.KIND_QA, pid)
    auth.audit(user["id"], "web", "profile_delete", f"qa:{pid}")
    return OkOut(message="已删除")


@router.post("/qa/{pid}/default", response_model=OkOut)
def set_default_qa(pid: int, user=Depends(auth.current_user)):
    profiles.update_profile(user["id"], profiles.KIND_QA, pid, {"is_default": True})
    auth.audit(user["id"], "web", "profile_set_default", f"qa:{pid}")
    return OkOut(message="已设为默认")


@router.post("/qa/test")
def test_qa(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, model, key = _resolve_test_values(user["id"], profiles.KIND_QA, payload)
    if not model:
        return {"ok": False, "message": "请先填写模型名称"}
    ok, message = llm.test_connection(base, key, model, timeout=20.0)
    auth.audit(user["id"], "web", "profile_test", f"qa ok={ok}")
    return {"ok": ok, "message": message}


@router.post("/qa/models")
def qa_models(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, _model, key = _resolve_test_values(user["id"], profiles.KIND_QA, payload)
    try:
        models = llm.list_models(base, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}

# ---------- 重排序接口 ----------
@router.get("/rerank")
def list_rerank(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "list_profiles", "rerank")
    return profiles.list_profiles(user["id"], profiles.KIND_RERANK)


@router.post("/rerank", status_code=201)
def create_rerank(payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.create_profile(user["id"], profiles.KIND_RERANK, payload.model_dump())
    auth.audit(user["id"], "web", "profile_create", "rerank")
    return r


@router.put("/rerank/{pid}")
def update_rerank(pid: int, payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.update_profile(user["id"], profiles.KIND_RERANK, pid, payload.model_dump())
    auth.audit(user["id"], "web", "profile_update", f"rerank:{pid}")
    return r


@router.delete("/rerank/{pid}", response_model=OkOut)
def delete_rerank(pid: int, user=Depends(auth.current_user)):
    profiles.delete_profile(user["id"], profiles.KIND_RERANK, pid)
    auth.audit(user["id"], "web", "profile_delete", f"rerank:{pid}")
    return OkOut(message="已删除")


@router.post("/rerank/{pid}/default", response_model=OkOut)
def set_default_rerank(pid: int, user=Depends(auth.current_user)):
    profiles.update_profile(user["id"], profiles.KIND_RERANK, pid, {"is_default": True})
    auth.audit(user["id"], "web", "profile_set_default", f"rerank:{pid}")
    return OkOut(message="已设为默认")


@router.post("/rerank/test")
def test_rerank_profile(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, model, key = _resolve_test_values(user["id"], profiles.KIND_RERANK, payload)
    ok, message = rerank.test_rerank(base, key, model, timeout=15.0)
    auth.audit(user["id"], "web", "profile_test", f"rerank ok={ok}")
    return {"ok": ok, "message": message}


@router.post("/rerank/models")
def rerank_models(payload: ProfileTestIn, user=Depends(auth.current_user)):
    base, _model, key = _resolve_test_values(user["id"], profiles.KIND_RERANK, payload)
    try:
        models = llm.list_models(base, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}


# ---------- OCR 接口 ----------
def _resolve_ocr_test_values(user_id: int, payload: ProfileTestIn) -> tuple[str, str, str, str, str, dict]:
    """解析 OCR 测试参数：(engine, model_id, base_url, model, api_key, options)。"""
    opts: dict = {}
    if payload.profile_id:
        row = profiles.get_profile_raw(user_id, profiles.KIND_OCR, payload.profile_id)
        if row is None:
            raise HTTPException(status_code=404, detail="接口不存在")
        engine = str(payload.engine or row["engine"] or "local").strip().lower()
        model_id = payload.model_id if payload.model_id is not None else (row["model_id"] or "")
        base = payload.base_url or row["base_url"]
        model = payload.model or row["model"]
        key = payload.api_key
        if key is None or key == "" or "*" in key:
            key = row["api_key"]
        raw = row["options"] if "options" in row.keys() else "{}"
        try:
            opts = json.loads(raw or "{}") if isinstance(raw, str) else (raw or {})
        except Exception:  # noqa: BLE001
            opts = {}
        return engine, str(model_id).strip(), str(base).strip(), str(model).strip(), str(key), opts
    engine = str(payload.engine or "local").strip().lower()
    model_id = str(payload.model_id or "").strip()
    base = str(payload.base_url or "").strip()
    model = str(payload.model or "").strip()
    key = payload.api_key
    if key is None or key == "" or "*" in key:
        dflt = profiles.default_profile(user_id, profiles.KIND_OCR)
        key = dflt["api_key"] if dflt else ""
    return engine, model_id, base, model, str(key or ""), (payload.options or {})


@router.get("/ocr")
def list_ocr(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "list_profiles", "ocr")
    return profiles.list_profiles(user["id"], profiles.KIND_OCR)


@router.post("/ocr", status_code=201)
def create_ocr(payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.create_profile(user["id"], profiles.KIND_OCR, payload.model_dump())
    auth.audit(user["id"], "web", "profile_create", "ocr")
    return r


@router.put("/ocr/{pid}")
def update_ocr(pid: int, payload: ProfileIn, user=Depends(auth.current_user)):
    r = profiles.update_profile(user["id"], profiles.KIND_OCR, pid, payload.model_dump())
    auth.audit(user["id"], "web", "profile_update", f"ocr:{pid}")
    return r


@router.delete("/ocr/{pid}", response_model=OkOut)
def delete_ocr(pid: int, user=Depends(auth.current_user)):
    profiles.delete_profile(user["id"], profiles.KIND_OCR, pid)
    auth.audit(user["id"], "web", "profile_delete", f"ocr:{pid}")
    return OkOut(message="已删除")


@router.post("/ocr/{pid}/default", response_model=OkOut)
def set_default_ocr(pid: int, user=Depends(auth.current_user)):
    profiles.update_profile(user["id"], profiles.KIND_OCR, pid, {"is_default": True})
    auth.audit(user["id"], "web", "profile_set_default", f"ocr:{pid}")
    return OkOut(message="已设为默认")


@router.post("/ocr/test")
def test_ocr_profile(payload: ProfileTestIn, user=Depends(auth.current_user)):
    engine, model_id, base, model, key, options = _resolve_ocr_test_values(user["id"], payload)
    ok, message = ocr.test_ocr(engine, model_id, base, key, model, options=options)
    auth.audit(user["id"], "web", "profile_test", f"ocr ok={ok}")
    return {"ok": ok, "message": message}


@router.post("/ocr/models")
def ocr_remote_models(payload: ProfileTestIn, user=Depends(auth.current_user)):
    """远程视觉接口：拉取上游模型列表。"""
    base = str(payload.base_url or "").strip()
    key = payload.api_key
    if key is None or key == "" or "*" in key:
        dflt = profiles.default_profile(user["id"], profiles.KIND_OCR)
        key = dflt["api_key"] if dflt else ""
    if not base:
        raise HTTPException(status_code=400, detail="请先填写接口地址")
    try:
        models = llm.list_models(base, str(key), timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}
