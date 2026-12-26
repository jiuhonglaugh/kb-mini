"""切块方法出参归一化。"""
from __future__ import annotations

import json

from ..common import normalize_type
from .. import method_scope as ms


def _chunk_method_out(row, viewer_id: int = 0, teams: dict | None = None) -> dict:
    d = dict(row)
    try:
        raw_types = json.loads(d.get("types") or "[]")
    except Exception:  # noqa: BLE001
        raw_types = []
    # 去重并归一同义类型（markdown→md、jsonl→json）
    seen, types = set(), []
    for t in raw_types:
        nt = normalize_type(t)
        if nt and nt not in seen:
            seen.add(nt)
            types.append(nt)
    d["types"] = types
    d["enabled"] = bool(d.get("enabled", 1))
    d["is_builtin"] = bool(d.get("is_builtin", 0))
    d["is_default"] = bool(d.get("is_default", 0))
    d["group_id"] = str(d.get("group_id") or "")
    d["sort_order"] = int(d.get("sort_order") or 0)
    # 共享范围：user=个人（只有自己可见）/ team=团队共享（团队成员可见，所有者·管理员·创建者可改）
    sc = "team" if d.get("scope") == "team" else "user"
    d["scope"] = sc
    tid = int(d.get("team_id") or 0) if sc == "team" else 0
    d["team_id"] = tid
    if sc == "team":
        d["team_name"] = (teams or {}).get(tid, {}).get("name", "")
        d["can_edit"] = bool(viewer_id) and ms.can_manage_team_method(viewer_id, tid, int(d.get("user_id") or 0))
    else:
        d["team_name"] = ""
        d["can_edit"] = (not viewer_id) or int(d.get("user_id") or 0) == int(viewer_id)
    return d
