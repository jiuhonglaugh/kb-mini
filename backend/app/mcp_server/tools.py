"""MCP 工具：身份仅来自请求 Token，所有查询走 services 层并写审计。"""
from __future__ import annotations

import json

from fastapi import HTTPException
from mcp.server.fastmcp import Context

from .. import auth, feedback_service, services, token_scope
from .access import mcp


def _user_from_ctx(ctx: Context) -> dict:
    request = ctx.request_context.request
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif request.headers.get("X-API-Key"):
        token = request.headers.get("X-API-Key", "").strip()
    row = auth.resolve_api_token(token) if token else None
    if row is None:
        raise ValueError("无效或缺失的 API Token，请在请求头提供 Authorization: Bearer <token>")
    # MCP 始终强制按 token 的文档权限过滤；把范围注入 contextvar 供 services 层读取。
    # 同时记录来源 IP 与渠道，让 services 层的越权拒绝审计也能正确归因到 mcp。
    token_scope.apply(row["id"], row["tid"], channel="mcp")
    auth.set_audit_ip(_ip(ctx))
    # MCP 显式用 "mcp" 渠道，清掉可能残留的 REST 覆盖标记，避免审计归因错乱
    auth.clear_audit_channel()
    return row


def _ip(ctx: Context) -> str:
    request = ctx.request_context.request
    return auth.resolve_ip(request.headers, request.client.host if request.client else "")


@mcp.tool()
def list_knowledge_bases(ctx: Context, keyword: str | None = None) -> str:
    """列出当前用户可访问的知识库，含每个库的文档清单（文档 id + 文件名）、文档数与切块数。

    keyword（可选）：按 文件名 / 库名 / 库描述 模糊过滤，用于快速定位「某个文档在哪个知识库」。
    建议先调用本工具确认文档所在知识库，再用其 id 调用 retrieve(kb_id=...)；
    retrieve 不传 kb_id 时会在你的全部可见知识库中检索（结果可能较慢/较杂）。
    """
    user = _user_from_ctx(ctx)
    kbs = services.list_kbs(user["id"])
    kw = (keyword or "").strip().lower()
    # 只保留当前 token 有授权文档的库
    allowed_kbs = token_scope.scoped_kb_ids(user["id"], [k["id"] for k in kbs]) or []
    visible = []
    for k in kbs:
        if k["id"] not in allowed_kbs:
            continue
        # 该库中 token 可见的文档（list_documents 内部已按 token 文档权限过滤）
        try:
            docs = services.list_documents(user["id"], k["id"])
        except Exception:  # noqa: BLE001 - 无搜索权限的库直接跳过
            docs = []
        docs = [d for d in docs if d.get("status", "ready") == "ready"]
        doc_count = len(docs)
        if doc_count == 0:
            continue
        if kw:
            name_hit = kw in (str(k.get("name") or "") + " " + str(k.get("description") or "")).lower()
            doc_hits = [d for d in docs if kw in str(d.get("filename") or "").lower()]
            if doc_hits:
                docs = doc_hits
            elif not name_hit:
                continue
        visible.append({
            "id": k["id"], "name": k["name"], "description": k["description"],
            "doc_count": doc_count, "chunk_count": k["chunk_count"],
            "documents": [{"id": d["id"], "filename": d["filename"]} for d in docs[:50]],
            "documents_truncated": len(docs) > 50,
        })
    auth.audit(user["id"], "mcp", "list_kb", f"keyword={keyword}" if keyword else "", ip=_ip(ctx))
    return json.dumps(visible, ensure_ascii=False)


@mcp.tool()
def list_documents(kb_id: int, ctx: Context) -> str:
    """列出指定知识库中的文档（含文档 id、文件名、切块数、状态）。"""
    user = _user_from_ctx(ctx)
    docs = services.list_documents(user["id"], kb_id)
    auth.audit(user["id"], "mcp", "list_docs", f"kb={kb_id}", ip=_ip(ctx))
    return json.dumps(docs, ensure_ascii=False)


@mcp.tool()
def retrieve(
    query: str,
    ctx: Context,
    kb_id: int | None = None,
    doc_ids: list[int] | None = None,
    top_k: int | None = None,
    threshold: float | None = None,
    hybrid: bool | None = None,
    rerank: bool | None = None,
    rewrite: bool | None = None,
) -> str:
    """对知识库做语义检索，返回相关片段、得分与出处（可选取重排序精排）。

    问题改写：若当前 API Token 开启了服务端问题改写（低分兜底 / 总是改写），检索时会自动用已配置的
    问答模型生成 1~3 条检索查询补充召回，原始问题始终参与；返回里的 rewrite / rewritten_queries 可查看
    是否生效及改写结果。rewrite 参数可单次覆盖：true=本次总是改写，false=本次不改写，不传沿用 Token 设置。

    范围：kb_id=指定知识库（可先用 list_knowledge_bases 确认文档所在库）；doc_ids=只在这些文档里检索；
    两者都不传时在你的全部可见知识库中检索（不必先猜 kb_id）。
    结果里的 interaction_id 用于回答完成后调用 submit_feedback 回传本次检索是否有用。
    若返回结果为空或分数都很低（hit=false / 低于参考线），先核验再定性，不要凭感觉归为库外：
      1) 调用 list_knowledge_bases(keyword=问题关键词) 看可见文档清单里有没有相关主题文档；
      2) 清单里有相关文档却没召回 → 属于「库里本应有却没查到」的召回缺陷：可先降 threshold / 加大 top_k 复检，
         回答完成后仍须 submit_feedback(interaction_id, rating=-1, reason="not_found")，系统会计入差评率与调参建议；
      3) 清单里确实没有相关文档，且复检仍无结果 → 属于问题超出知识库覆盖范围：直接如实回答「知识库中没有相关信息」，
         不要给差评，也不必调用 submit_feedback；确需留痕可传 reason=out_of_scope（不计差评率与调参）。
         注意：只有本次检索 hit=false（完全没有召回任何片段）才可能是库外问题；只要返回过片段，就说明库里
         有相关内容，不属于库外，应按第 2 步给差评。
    """
    user = _user_from_ctx(ctx)
    # 未指定库但指定了文档：文档同属一个库时回填 kb_id，审计/库级参数能归属到该库
    eff_kb_id = kb_id if kb_id is not None else services.infer_kb_id(doc_ids)
    result = services.retrieve(
        user["id"], eff_kb_id, query, top_k, threshold, hybrid,
        save=True, channel="mcp", doc_ids=doc_ids, rerank=rerank, rewrite=rewrite,
    )
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def get_document(doc_id: int, ctx: Context) -> str:
    """获取单个文档的元数据。"""
    user = _user_from_ctx(ctx)
    doc = services.get_document(user["id"], doc_id)
    auth.audit(user["id"], "mcp", "get_doc", f"doc={doc_id}", ip=_ip(ctx))
    return json.dumps(doc, ensure_ascii=False)


@mcp.tool()
def get_chunks(doc_id: int, ctx: Context) -> str:
    """获取文档的全部切块内容。"""
    user = _user_from_ctx(ctx)
    chunks = services.get_chunks(user["id"], doc_id)
    auth.audit(user["id"], "mcp", "get_chunks", f"doc={doc_id}", ip=_ip(ctx))
    return json.dumps(chunks, ensure_ascii=False)


@mcp.tool()
def submit_feedback(
    interaction_id: int,
    rating: int,
    ctx: Context,
    reason: str = "",
    comment: str = "",
    answer: str = "",
) -> str:
    """回答完成后，对本次检索质量做一次自评并回传（仅用于改进知识库召回质量）。

    interaction_id: retrieve 工具返回结果里的 interaction_id。
    rating: 1=召回片段确实支撑了回答；-1=知识库里本应有相关内容却没召回或召回错误（必须至少给一个 reason）。
    判定边界（先核验、再下结论，不要凭感觉）：
      - 库里本应有、却没查到 → 这就是真实召回缺陷，必须回传 rating=-1 + not_found / irrelevant_source 等原因，
        系统计入差评率、差评工作台与调参建议；不要因为「最终没答出来」就放过。
      - 问题超出知识库覆盖范围（本次检索 hit=false 完全没召回，且 list_knowledge_bases 的文档清单里确实
        没有相关内容，降阈值/加 top_k 复检仍无结果）→ 属于正常「无答案」，不要给 -1 差评，也不必调用本工具；
        确需记录可用 reason=out_of_scope（系统不计差评率/待处理/调参建议，仅在「库外待复核」里单独列出，
        由人工确认是否误判）。用 out_of_scope 时**必须在 comment 里写明核验依据**（查了哪些关键词、
        文档清单里有什么），便于人工复核。
      - 严禁在本次检索有命中片段（hit=true）的情况下回传 out_of_scope：有命中就说明库里有相关内容，
        答不好属于 not_found / irrelevant_source / incomplete / wrong_answer 等真实差评。此类记录系统会被
        标为「疑似误判」并要求复核，请一开始就给正确的原因。
      - not_found 仅表示「库里本应有却没找到」，不要用它表示库外问题。
    reason: 原因代码，多个用逗号分隔；rating=-1 时可选：
            not_found（库里本应有相关内容却没找到）、
            irrelevant_source（召回的片段与问题不相关/答非所问）、
            incomplete（片段不完整，缺少回答要点）、
            wrong_answer（片段内容与问题不符或有误）、
            out_of_scope（问题超出知识库覆盖范围，不计入差评）、
            other（其他）。
    comment: 可选，一句话补充说明（最多 500 字）。
    answer: 可选，你最终给用户的回答文本（写入反馈快照，便于在差评工作台按答案关键词搜索）。
    """
    user = _user_from_ctx(ctx)
    try:
        res = feedback_service.submit_interaction_feedback(
            int(interaction_id),
            {"rating": rating, "reason": reason, "comment": comment, "answer": answer},
            user, channel="mcp", source="model",
        )
        return json.dumps({"ok": True, **res}, ensure_ascii=False)
    except HTTPException as e:
        return json.dumps({"ok": False, "error": str(e.detail)}, ensure_ascii=False)
