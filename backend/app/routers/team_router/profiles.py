"""团队模型接口（embedding / qa / rerank / ocr）：团队 owner/admin 维护，成员可读。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, llm, ocr, permissions, profiles, rerank
from ...schemas import OkOut, ProfileIn, ProfileTestIn
from .common import _channel, _require_team_admin_or_owner, _team_or_404

router = APIRouter()


# ---------- 团队模型接口（团队 owner/admin 维护；成员可读） ----------
_TEAM_KINDS = {
    "embedding": profiles.KIND_EMBEDDING,
    "qa": profiles.KIND_QA,
    "rerank": profiles.KIND_RERANK,
    "ocr": profiles.KIND_OCR,
}


def _team_kind(kind: str) -> str:
    k = _TEAM_KINDS.get((kind or "").strip().lower())
    if k is None:
        raise HTTPException(status_code=404, detail="接口类型仅支持 embedding / qa / rerank / ocr")
    return k


def _require_team_member(user: dict, team_id: int) -> None:
    if permissions.is_admin(user):
        return
    if permissions.get_team_role(int(user["id"]), team_id) is None:
        raise HTTPException(status_code=403, detail="不是该团队成员")


def _resolve_team_test_values(team_id: int, kind: str, payload: ProfileTestIn) -> tuple[str, str, str]:
    """团队接口测试：优先表单未保存值，其次指定/默认团队接口的已存值。"""
    if payload.profile_id:
        row = profiles.get_profile_raw(team_id, kind, payload.profile_id, scope=profiles.SCOPE_TEAM)
        if row is None:
            raise HTTPException(status_code=404, detail="接口不存在")
        base = payload.base_url or row["base_url"]
        model = payload.model or (row["model"] if "model" in row.keys() else "")
        key = payload.api_key
        if key is None or key == "" or "*" in key:
            key = row["api_key"]
        return str(base).strip(), str(model).strip(), str(key)
    base = str(payload.base_url or "").strip()
    model = str(payload.model or "").strip()
    key = payload.api_key
    if key is None or key == "" or "*" in key:
        dflt = profiles.default_profile(team_id, kind, scope=profiles.SCOPE_TEAM)
        key = dflt["api_key"] if dflt else ""
    if not base:
        raise HTTPException(status_code=400, detail="请先填写接口地址")
    return base, model, str(key)


def _resolve_team_ocr_test_values(team_id: int, payload: ProfileTestIn) -> tuple[str, str, str, str, str, dict]:
    """团队 OCR 接口测试参数：(engine, model_id, base_url, model, api_key)。"""
    opts: dict = {}
    if payload.profile_id:
        row = profiles.get_profile_raw(team_id, profiles.KIND_OCR, payload.profile_id, scope=profiles.SCOPE_TEAM)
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
        dflt = profiles.default_profile(team_id, profiles.KIND_OCR, scope=profiles.SCOPE_TEAM)
        key = dflt["api_key"] if dflt else ""
    return engine, model_id, base, model, str(key or ""), (payload.options or {})


@router.get("/teams/{team_id}/profiles/{kind}")
def list_team_profiles(team_id: int, kind: str, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_member(user, team_id)
    return profiles.list_profiles(team_id, _team_kind(kind), scope=profiles.SCOPE_TEAM)


@router.post("/teams/{team_id}/profiles/{kind}", status_code=201)
def create_team_profile(team_id: int, kind: str, payload: ProfileIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    r = profiles.create_profile(team_id, k, payload.model_dump(), scope=profiles.SCOPE_TEAM, created_by=user["id"])
    auth.audit(user["id"], _channel(), "profile_create", f"team={team_id} {k}", team_id=team_id)
    return r


@router.post("/teams/{team_id}/profiles/{kind}/test")
def test_team_profile(team_id: int, kind: str, payload: ProfileTestIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    if k == profiles.KIND_OCR:
        engine, model_id, base, model, key, options = _resolve_team_ocr_test_values(team_id, payload)
        ok, message = ocr.test_ocr(engine, model_id, base, key, model, options=options)
    else:
        base, model, key = _resolve_team_test_values(team_id, k, payload)
        if k == profiles.KIND_EMBEDDING:
            ok, message = llm.test_embedding(base, key, model, timeout=20.0)
        elif k == profiles.KIND_RERANK:
            ok, message = rerank.test_rerank(base, key, model, timeout=15.0)
        else:
            if not model:
                return {"ok": False, "message": "请先填写模型名称"}
            ok, message = llm.test_connection(base, key, model, timeout=20.0)
    auth.audit(user["id"], _channel(), "profile_test", f"team={team_id} {k} ok={ok}", team_id=team_id)
    return {"ok": ok, "message": message}


@router.post("/teams/{team_id}/profiles/{kind}/models")
def team_profile_models(team_id: int, kind: str, payload: ProfileTestIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    base, _model, key = _resolve_team_test_values(team_id, k, payload)
    try:
        models = llm.list_models(base, key, timeout=15.0)
    except llm.LLMError as e:
        return {"ok": False, "models": [], "error": str(e)}
    return {"ok": True, "models": models}


@router.put("/teams/{team_id}/profiles/{kind}/{pid}")
def update_team_profile(team_id: int, kind: str, pid: int, payload: ProfileIn,
                        user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    r = profiles.update_profile(team_id, k, pid, payload.model_dump(), scope=profiles.SCOPE_TEAM)
    auth.audit(user["id"], _channel(), "profile_update", f"team={team_id} {k}:{pid}", team_id=team_id)
    return r


@router.delete("/teams/{team_id}/profiles/{kind}/{pid}", response_model=OkOut)
def delete_team_profile(team_id: int, kind: str, pid: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    profiles.delete_profile(team_id, k, pid, scope=profiles.SCOPE_TEAM)
    auth.audit(user["id"], _channel(), "profile_delete", f"team={team_id} {k}:{pid}", team_id=team_id)
    return OkOut(message="已删除")


@router.post("/teams/{team_id}/profiles/{kind}/{pid}/default", response_model=OkOut)
def set_default_team_profile(team_id: int, kind: str, pid: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    k = _team_kind(kind)
    profiles.update_profile(team_id, k, pid, {"is_default": True}, scope=profiles.SCOPE_TEAM)
    auth.audit(user["id"], _channel(), "profile_set_default", f"team={team_id} {k}:{pid}", team_id=team_id)
    return OkOut(message="已设为默认")
