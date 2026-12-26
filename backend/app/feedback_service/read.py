"""反馈读路径：单条反馈查询与问答历史列表的评分挂载。"""
from __future__ import annotations

from ..database import get_db
from .common import _feedback_out


# ---------------------------------------------------------------- 读路径：单条 / 列表挂载
def get_feedback(qa_id: int, user_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM feedback WHERE qa_id=? AND user_id=?", (qa_id, user_id)
        ).fetchone()
    if row is None:
        return None
    out = _feedback_out(dict(row))
    return {
        "rating": out["rating"], "reason": out["reason"], "reason_labels": out["reason_labels"],
        "comment": out["comment"], "handled": out["handled"], "linked_case_id": out["linked_case_id"],
        "cause": out["cause"], "updated_at": out["updated_at"],
    }


def attach_ratings(items: list[dict], user_id: int) -> None:
    """给 list_qa_history 的 items 批量补 feedback_rating / feedback_unhandled。"""
    ids = [int(it["id"]) for it in items if it.get("id") is not None]
    if not ids:
        return
    marks = ",".join("?" for _ in ids)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT qa_id, rating, handled FROM feedback WHERE user_id=? AND qa_id IN ({marks})",
            (user_id, *ids),
        ).fetchall()
    by_qa = {int(r["qa_id"]): (int(r["rating"]), bool(int(r["handled"] or 0))) for r in rows}
    for it in items:
        hit = by_qa.get(int(it["id"]))
        it["feedback_rating"] = hit[0] if hit else 0
        it["feedback_unhandled"] = bool(hit and hit[0] == -1 and not hit[1])
