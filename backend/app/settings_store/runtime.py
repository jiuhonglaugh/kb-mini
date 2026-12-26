"""设置与运行时状态的联动：指纹失配统计、参数来源判定。"""
from __future__ import annotations

from ..database import get_db
from .common import EDITABLE, _read_stored
from .read import effective


def embedding_fingerprint_mismatch_count(user_id: int) -> int:
    """统计当前用户因配置变更导致指纹失配的知识库数量。"""
    from .. import embedding

    cfg = effective(user_id)
    info = embedding.ensure_info(cfg)
    fp = info.fingerprint
    with get_db() as conn:
        rows = conn.execute(
            "SELECT embed_url, embed_model, embed_dim FROM knowledge_bases WHERE user_id=?",
            (user_id,),
        ).fetchall()
    return sum(
        1 for r in rows
        if f"{r['embed_url']}|{r['embed_model']}|{r['embed_dim']}" != fp
    )


def sources(user_id: int) -> dict[str, str]:
    """各可配项当前值的来源，供前端「本次生效参数」提示条展示。

    - personal：该用户自己保存过；
    - sysconfig：管理员在「系统设置 → 系统参数」里改过（全局热生效）；
    - system：沿用 .env / 环境变量默认值。
    """
    from .. import runtime_config

    stored = _read_stored(user_id)
    sys_over = runtime_config.overridden_keys()
    return {
        k: ("personal" if k in stored else ("sysconfig" if k in sys_over else "system"))
        for k in EDITABLE
    }
