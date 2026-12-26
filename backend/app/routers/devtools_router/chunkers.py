"""切块器列表、自定义切块插件管理与切块预览路由。"""
from __future__ import annotations

from fastapi import Depends, HTTPException

from ... import auth, chunkers, chunking, settings_store
from ...schemas import ChunkPreviewIn
from .common import router


@router.get("/chunkers")
def list_chunkers(user=Depends(auth.current_user)):
    """列出可用切块器（内置 + 自定义插件），供设置页选择。"""
    cfg = settings_store.effective(user["id"])
    return {
        "chunkers": chunkers.list_chunkers(cfg),
        "current": cfg.get("chunker", "auto"),
    }


@router.post("/chunkers/plugins")
def add_chunker_plugin(payload: dict, user=Depends(auth.current_user)):
    """新增一个"分隔符/正则"自定义切块插件（存到当前用户配置）。"""
    name = str(payload.get("name", "")).strip()
    rule = str(payload.get("rule", "regex")).strip()
    value = str(payload.get("value", ""))
    if not name:
        raise HTTPException(status_code=400, detail="插件名称不能为空")
    if rule not in ("regex", "delimiter"):
        raise HTTPException(status_code=400, detail="规则类型只能是 regex 或 delimiter")
    if rule == "regex" and value:
        import re as _re
        try:
            _re.compile(value)
        except _re.error as e:
            raise HTTPException(status_code=400, detail=f"正则表达式无效：{e}")
    cfg = settings_store.effective(user["id"])
    plugins = list(cfg.get("chunker_plugins") or [])
    # 生成唯一 id
    import uuid
    cid = "custom:" + (str(payload.get("id") or "").strip() or uuid.uuid4().hex[:8])
    if any(p.get("id") == cid for p in plugins):
        raise HTTPException(status_code=409, detail="插件标识已存在")
    plugins.append({
        "id": cid,
        "name": name,
        "description": str(payload.get("description", "")).strip() or "自定义规则插件",
        "rule": rule,
        "value": value,
        "formats": [str(x).strip() for x in (payload.get("formats") or []) if str(x).strip()],
    })
    settings_store.update(user["id"], {"chunker_plugins": plugins})
    return {"ok": True, "id": cid, "chunkers": chunkers.list_chunkers(settings_store.effective(user["id"]))}


@router.delete("/chunkers/plugins/{cid:path}")
def delete_chunker_plugin(cid: str, user=Depends(auth.current_user)):
    """删除当前用户的一个自定义切块插件。"""
    cfg = settings_store.effective(user["id"])
    plugins = list(cfg.get("chunker_plugins") or [])
    kept = [p for p in plugins if p.get("id") != cid]
    if len(kept) == len(plugins):
        raise HTTPException(status_code=404, detail="插件不存在")
    settings_store.update(user["id"], {"chunker_plugins": kept})
    # 若当前选中了该插件，回退到 auto
    if cfg.get("chunker") == cid:
        settings_store.update(user["id"], {"chunker": "auto"})
    return {"ok": True, "chunkers": chunkers.list_chunkers(settings_store.effective(user["id"]))}


@router.post("/chunk-preview")
def chunk_preview(payload: ChunkPreviewIn, user=Depends(auth.current_user)):
    """按当前用户切块配置把文本切块，返回块列表（不入库）。"""
    cfg = settings_store.effective(user["id"])
    cs = payload.chunk_size or cfg["chunk_size"]
    co = payload.chunk_overlap if payload.chunk_overlap is not None else cfg["chunk_overlap"]
    text = payload.text or ""
    if payload.remove_blank_lines:
        text = chunking.strip_blank_lines(text)
    chunks, used = chunkers.split(
        text, cs, co, cfg,
        chunker_id=payload.chunker, filename=payload.filename or "",
    )
    return {
        "chunks": chunks, "count": len(chunks),
        "chunk_size": cs, "chunk_overlap": co, "chunker": used,
    }
