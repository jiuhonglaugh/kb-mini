"""知识库服务：向量化接口指纹兼容性校验。"""
from __future__ import annotations

from fastapi import HTTPException

from ... import embedding, permissions
from ...database import get_db
from ..common import _kb_embed_cfg
from .query import get_kb


def check_kb_fingerprint(user_id: int, kb_id: int) -> None:
    """校验知识库当前绑定的向量化接口与其向量快照兼容。指纹以「模型+维度」为准。"""
    kb = get_kb(user_id, kb_id)
    if not kb.get("embed_model"):
        return  # 空库没有旧向量快照，按当前接口直接入库
    if kb.get("index_status") == "reindex_required":
        with get_db() as conn:
            doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE kb_id=? AND user_id=?", (kb_id, user_id)
            ).fetchone()[0]
        if doc_count == 0:
            return  # 历史空库仍标着待重建：放行，由首次上传建立新快照
        raise HTTPException(status_code=409, detail="知识库已更换向量化接口，请先重建索引后再检索")
    cfg, _row = _kb_embed_cfg(user_id, kb)
    info = embedding.ensure_info(cfg)
    if not embedding.model_matches(kb["embed_model"], info.model) or kb["embed_dim"] != info.dim:
        raise HTTPException(
            status_code=409,
            detail=(
                f"向量化模型或维度已变更（当前 {info.model}/{info.dim}维，"
                f"知识库为 {kb['embed_model']}/{kb['embed_dim']}维），请重建索引或改回原接口"
            ),
        )


def check_all_kb_fingerprints(user_id: int, kbs: list[dict] | None = None) -> None:
    """跨库校验：只要有一个库可用就放行；全部不兼容才报错。"""
    if kbs is None:
        vis = permissions.visible_kb_ids(user_id)
        if not vis:
            return
        marks = ",".join("?" for _ in vis)
        with get_db() as conn:
            kbs = [dict(r) for r in conn.execute(
                f"SELECT * FROM knowledge_bases WHERE id IN ({marks})", vis
            ).fetchall()]
    if not kbs:
        return
    for kb in kbs:
        if kb.get("index_status") == "reindex_required":
            continue
        if not kb.get("embed_model"):
            return  # 空库兼容当前接口
        try:
            cfg, _row = _kb_embed_cfg(user_id, kb)
            info = embedding.ensure_info(cfg)
            if embedding.model_matches(kb["embed_model"], info.model) and kb["embed_dim"] == info.dim:
                return  # 至少一个库兼容即放行
        except HTTPException:
            continue
    raise HTTPException(
        status_code=409,
        detail="所选知识库的向量化接口均不可用或不兼容，请检查接口配置或重建索引",
    )
