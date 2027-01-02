"""接口注册表：新建、更新、引用检查与删除。"""
from __future__ import annotations

import json

from fastapi import HTTPException

from ..database import get_db
from . import common as C
from .query import get_profile

def _ocr_options(raw) -> str:
    """OCR 扩展参数归一（本地引擎可调项，越界一律夹到合法区间）。

    - threads：CPU 线程数 1~32，默认 3
    - device：推理设备 cpu / gpu，默认 cpu
    - dpi：扫描版 PDF 页面渲染分辨率 72~400，默认 200（越高越清晰也越慢）
    - text_score：文字行置信度下限 0~1，默认 0.5（低于它的行直接丢弃，减少图上噪点）
    - det_limit_side：文字检测输入短边基准 320~2048，默认 736（调大后小字更易被检出，但更耗 CPU）
    - layout：是否按文字框坐标还原缩进版面，默认 true（关掉则退化为纯按行拼接）
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except Exception:  # noqa: BLE001
            raw = {}
    if not isinstance(raw, dict):
        raw = {}
    try:
        threads = int(raw.get("threads", 3))
    except (TypeError, ValueError):
        threads = 3
    threads = max(1, min(threads, 32))
    device = str(raw.get("device") or "cpu").strip().lower()
    if device not in ("cpu", "gpu"):
        device = "cpu"
    try:
        dpi = int(raw.get("dpi", 200))
    except (TypeError, ValueError):
        dpi = 200
    dpi = max(72, min(dpi, 400))
    try:
        text_score = float(raw.get("text_score", 0.5))
    except (TypeError, ValueError):
        text_score = 0.5
    text_score = round(max(0.0, min(text_score, 1.0)), 2)
    try:
        det_limit_side = int(raw.get("det_limit_side", 736))
    except (TypeError, ValueError):
        det_limit_side = 736
    det_limit_side = max(320, min(det_limit_side, 2048))
    layout = raw.get("layout", True)
    if isinstance(layout, str):
        layout = layout.strip().lower() not in ("0", "false", "no", "off", "")
    layout = bool(layout)
    return json.dumps({
        "threads": threads, "device": device, "dpi": dpi, "text_score": text_score,
        "det_limit_side": det_limit_side, "layout": layout,
    }, ensure_ascii=False)


def _ocr_validate(engine: str, model_id: str, base_url: str, model: str) -> str:
    """校验 OCR 接口的必填项；返回错误文案，空串表示通过。"""
    if engine not in ("local", "vision"):
        return "OCR 引擎类型仅支持 local（本地引擎）或 vision（远程视觉接口）"
    if engine == "local":
        from .. import ocr
        if ocr.get_model(model_id) is None:
            return "请选择已支持的本地 OCR 模型"
        rt = ocr.local_runtime()
        if not rt.get("available"):
            # 精简版（slim）镜像不含本地 OCR 推理组件，只允许保存远程视觉接口
            return rt.get("reason") or "当前镜像不含本地 OCR 组件，请改用远程视觉接口"
        return ""
    if not base_url.strip():
        return "远程视觉接口需填写接口地址"
    if not model.strip():
        return "远程视觉接口需填写模型名称"
    return ""


def create_profile(owner_id: int, kind: str, payload: dict, scope: str = C.SCOPE_USER,
                   created_by: int = 0) -> dict:
    t = C._table(kind)
    scope = C._scope(scope)
    fields = dict(payload)
    name = str(fields.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="名称不能为空")
    is_default = bool(fields.pop("is_default", False))
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        exists = conn.execute(
            f"SELECT 1 FROM {t} WHERE {where} AND name=?", (oid, name)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="接口名称已存在")
        cols: dict[str, object] = {
            "scope": scope, "name": name,
            "user_id": int(owner_id) if scope == C.SCOPE_USER else int(created_by or owner_id),
            "team_id": int(owner_id) if scope == C.SCOPE_TEAM else 0,
            "created_by": int(created_by or owner_id),
        }
        if kind == C.KIND_EMBEDDING:
            cols.update({
                "base_url": str(fields.get("base_url", "")).strip(),
                "api_key": str(fields.get("api_key", "") or ""),
                "model": str(fields.get("model", "") or "").strip(),
                "dimensions": int(fields.get("dimensions", 0) or 0),
                "batch_size": int(fields.get("batch_size", 32) or 32),
                "timeout": float(fields.get("timeout", 30.0) or 30.0),
                "max_retries": int(fields.get("max_retries", 3) or 3),
                "probe_text": str(fields.get("probe_text", "") or "知识库向量化服务连通性探测"),
            })
            if not cols["base_url"]:
                raise HTTPException(status_code=400, detail="接口地址不能为空")
        elif kind == C.KIND_QA:
            cols.update({
                "base_url": str(fields.get("base_url", "")).strip(),
                "api_key": str(fields.get("api_key", "") or ""),
                "model": str(fields.get("model", "") or "").strip(),
                "enabled": 0 if fields.get("enabled") is False else 1,
                "timeout": float(fields.get("timeout", 60.0) or 60.0),
            })
            if not cols["base_url"] or not cols["model"]:
                raise HTTPException(status_code=400, detail="接口地址与模型名称不能为空")
        elif kind == C.KIND_OCR:
            engine = str(fields.get("engine") or "local").strip().lower()
            model_id = str(fields.get("model_id") or "").strip()
            base_url = str(fields.get("base_url") or "").strip()
            model = str(fields.get("model") or "").strip()
            err = _ocr_validate(engine, model_id, base_url, model)
            if err:
                raise HTTPException(status_code=400, detail=err)
            cols.update({
                "engine": engine,
                "model_id": model_id,
                "base_url": base_url,
                "api_key": str(fields.get("api_key") or ""),
                "model": model,
                "options": _ocr_options(fields.get("options")),
                "enabled": 0 if fields.get("enabled") is False else 1,
                "timeout": float(fields.get("timeout") or (60.0 if engine == "vision" else 30.0)),
            })
        else:  # KIND_RERANK：地址必填，模型可空（部分服务单模型）
            en = fields.get("enabled")
            cols.update({
                "base_url": str(fields.get("base_url") or "").strip(),
                "api_key": str(fields.get("api_key") or ""),
                "model": str(fields.get("model") or "").strip(),
                "enabled": int(bool(en)) if en is not None else 1,
                "timeout": float(fields.get("timeout") or 15.0),
            })
            if not cols["base_url"]:
                raise HTTPException(status_code=400, detail="接口地址不能为空")

        has_default = conn.execute(
            f"SELECT 1 FROM {t} WHERE {where} AND is_default=1 LIMIT 1", (oid,)
        ).fetchone()
        if is_default or has_default is None:
            conn.execute(f"UPDATE {t} SET is_default=0 WHERE {where}", (oid,))
            cols["is_default"] = 1

        keys = list(cols.keys())
        marks = ",".join("?" for _ in keys)
        cur = conn.execute(
            f"INSERT INTO {t}({','.join(keys)}) VALUES({marks})",
            [cols[k] for k in keys],
        )
        pid = cur.lastrowid
    return get_profile(owner_id, kind, pid, scope)


def update_profile(owner_id: int, kind: str, profile_id: int, payload: dict,
                   scope: str = C.SCOPE_USER) -> dict:
    t = C._table(kind)
    scope = C._scope(scope)
    get_profile(owner_id, kind, profile_id, scope)  # 存在性 + 归属校验
    fields = dict(payload)
    is_default = fields.pop("is_default", None)
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        sets: list[str] = []
        vals: list = []
        if "name" in fields and fields["name"] is not None:
            name = str(fields["name"]).strip()
            if not name:
                raise HTTPException(status_code=400, detail="名称不能为空")
            dup = conn.execute(
                f"SELECT 1 FROM {t} WHERE {where} AND name=? AND id<>?", (oid, name, profile_id)
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="接口名称已存在")
            sets.append("name=?"); vals.append(name)

        text_fields = ("base_url", "api_key", "model")
        num_fields = {
            C.KIND_EMBEDDING: ("dimensions", "batch_size", "timeout", "max_retries", "probe_text"),
            C.KIND_QA: ("timeout",),
            C.KIND_RERANK: ("timeout",),
            C.KIND_OCR: ("timeout",),
        }[kind]
        for k in text_fields:
            if k in fields and fields[k] is not None:
                # api_key 传空串或含掩码表示不改动
                if k == "api_key" and (str(fields[k]) == "" or "*" in str(fields[k])):
                    continue
                sets.append(f"{k}=?"); vals.append(str(fields[k]).strip() if k != "api_key" else str(fields[k]))
        for k in num_fields:
            if k in fields and fields[k] is not None:
                if k in ("dimensions", "batch_size", "max_retries"):
                    sets.append(f"{k}=?"); vals.append(int(fields[k]))
                elif k == "timeout":
                    sets.append(f"{k}=?"); vals.append(float(fields[k]))
                else:
                    sets.append(f"{k}=?"); vals.append(str(fields[k]))
        if kind == C.KIND_OCR:
            # OCR：engine / model_id / options 需按合并后的最终值校验
            row = conn.execute(f"SELECT * FROM {t} WHERE id=? AND {where}", (profile_id, oid)).fetchone()
            engine = fields.get("engine") if fields.get("engine") is not None else row["engine"]
            engine = str(engine or "local").strip().lower()
            if fields.get("engine") is not None:
                sets.append("engine=?"); vals.append(engine)
            model_id = row["model_id"]
            if fields.get("model_id") is not None:
                model_id = str(fields.get("model_id") or "").strip()
                sets.append("model_id=?"); vals.append(model_id)
            if fields.get("options") is not None:
                sets.append("options=?"); vals.append(_ocr_options(fields.get("options")))
            base = fields["base_url"] if fields.get("base_url") is not None else row["base_url"]
            mdl = fields["model"] if fields.get("model") is not None else row["model"]
            err = _ocr_validate(engine, model_id, str(base or ""), str(mdl or ""))
            if err:
                raise HTTPException(status_code=400, detail=err)

        if kind in (C.KIND_QA, C.KIND_RERANK, C.KIND_OCR) and "enabled" in fields and fields["enabled"] is not None:
            sets.append("enabled=?"); vals.append(int(bool(fields["enabled"])))

        if is_default is True:
            conn.execute(f"UPDATE {t} SET is_default=0 WHERE {where}", (oid,))
            sets.append("is_default=1")
        elif is_default is False:
            # 不允许取消唯一的默认：若这是唯一默认则忽略
            cur_default = conn.execute(
                f"SELECT id FROM {t} WHERE {where} AND is_default=1", (oid,)
            ).fetchall()
            if not (len(cur_default) == 1 and cur_default[0]["id"] == profile_id):
                sets.append("is_default=0")

        if sets:
            vals.append(profile_id); vals.append(oid)
            conn.execute(f"UPDATE {t} SET {','.join(sets)} WHERE id=? AND {where}", vals)
    return get_profile(owner_id, kind, profile_id, scope)


def referenced_kbs(profile_id: int) -> list[str]:
    """返回引用该向量化接口的知识库名称（不区分作用域，团队库也算）。"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT name FROM knowledge_bases WHERE embed_profile_id=? ORDER BY name", (profile_id,)
        ).fetchall()
    return [r["name"] for r in rows]


def delete_profile(owner_id: int, kind: str, profile_id: int, scope: str = C.SCOPE_USER) -> None:
    t = C._table(kind)
    scope = C._scope(scope)
    row = get_profile(owner_id, kind, profile_id, scope)
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        if kind == C.KIND_EMBEDDING:
            kbs = conn.execute(
                "SELECT name FROM knowledge_bases WHERE embed_profile_id=?", (profile_id,)
            ).fetchall()
            if kbs:
                names = "、".join(r["name"] for r in kbs)
                raise HTTPException(
                    status_code=409,
                    detail=f"该接口被知识库引用：{names}。请先将这些知识库改绑到其他接口后再删除。",
                )
        conn.execute(f"DELETE FROM {t} WHERE id=? AND {where}", (profile_id, oid))
        # 删掉默认后若还有其他接口，自动把最早的一条设为默认
        if row["is_default"]:
            rest = conn.execute(
                f"SELECT id FROM {t} WHERE {where} ORDER BY id LIMIT 1", (oid,)
            ).fetchone()
            if rest:
                conn.execute(f"UPDATE {t} SET is_default=1 WHERE id=?", (rest["id"],))
