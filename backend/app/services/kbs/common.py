"""知识库服务：重排参数校验与公共查询片段。"""
from __future__ import annotations

from fastapi import HTTPException

from ... import profiles

_KB_SELECT = """SELECT k.*,
                      ep.name AS embed_profile_name,
                      rp.name AS rerank_profile_name,
                      t.name AS team_name,
                      (SELECT COUNT(*) FROM documents d WHERE d.kb_id=k.id) AS doc_count,
                      (SELECT COUNT(*) FROM chunks c WHERE c.kb_id=k.id) AS chunk_count
               FROM knowledge_bases k
               LEFT JOIN embedding_profiles ep ON ep.id=k.embed_profile_id
               LEFT JOIN rerank_profiles rp ON rp.id=k.rerank_profile_id
               LEFT JOIN teams t ON t.id=k.team_id"""


def _validate_kb_rerank(user_id: int, team_id: int | None, pid: int | None) -> int | None:
    """校验知识库绑定的重排接口：团队库仅可绑本团队接口，个人库须本人可用且启用。"""
    if pid is None or pid == 0:
        return None
    pid = int(pid)
    if team_id is not None:
        row = profiles.get_profile_raw(
            int(team_id), profiles.KIND_RERANK, pid, scope=profiles.SCOPE_TEAM
        )
        if row is None or not int(row["enabled"] or 0):
            raise HTTPException(status_code=400, detail="团队知识库只能绑定本团队已启用的重排序接口")
    else:
        row = profiles.get_profile_by_id(profiles.KIND_RERANK, pid)
        if row is None or not profiles.can_use_profile(user_id, row) or not int(row["enabled"] or 0):
            raise HTTPException(status_code=404, detail="指定的重排序接口不存在或不可用")
    return pid


def _validate_kb_rerank_params(mult: int | None, min_score: float | None) -> tuple[int | None, float | None]:
    if mult is not None:
        if mult == 0:
            mult = None
        elif not 1 <= int(mult) <= 10:
            raise HTTPException(status_code=400, detail="候选池倍率须在 1~10 之间，0 表示沿用全局默认")
        else:
            mult = int(mult)
    if min_score is not None:
        if float(min_score) < 0:
            min_score = None
        elif not 0 <= float(min_score) <= 1:
            raise HTTPException(status_code=400, detail="精排过滤线须在 0~1 之间，-1 表示沿用全局默认")
        else:
            min_score = round(float(min_score), 4)
    return mult, min_score
