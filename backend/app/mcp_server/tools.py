"""MCP 工具：身份仅来自请求 Token，所有查询走 services 层并写审计。"""
from __future__ import annotations

import base64
import io
import json
import re

from fastapi import HTTPException
from mcp.server.fastmcp import Context
from mcp.types import CallToolResult, ImageContent, TextContent

from .. import auth, feedback_service, services, token_scope
from ..config import settings
from .access import mcp

# 图片块原图随 retrieve 结果以 MCP image content（base64）附带：dsh 等客户端会检查 image 块
# 的 mimeType（只支持 png/jpeg/webp/gif）并要求标准 base64，不符合或超限的直接跳过并在说明里列出。
_MCP_IMAGE_MIMES = {
    "image/png": "image/png",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/webp": "image/webp",
    "image/gif": "image/gif",
}
_MCP_MAX_IMAGES = 4
_MCP_MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 单张原图上限（base64 前）
# 长边未超限、体积也小于该值的图原样发送，不做重编码（避免无谓损画质）
_MCP_IMAGE_COMPRESS_MIN_BYTES = 400 * 1024
_IMG_LABEL_RE = re.compile(r"^\[(图\d+) 图片文字")


def _shrink_image(blob: bytes, mime: str) -> tuple[bytes, str, str]:
    """控制随 retrieve 返回的原图尺寸：长边超过 mcp_image_max_side 时等比缩放并转 JPEG。

    返回 (字节, mime, 变化说明)。GIF（可能是动图）、已足够小或处理失败时原样返回；
    mcp_image_max_side <= 0 表示不缩放不压缩。
    """
    max_side = int(getattr(settings, "mcp_image_max_side", 1600) or 0)
    quality = int(getattr(settings, "mcp_image_jpeg_quality", 85) or 85)
    quality = max(60, min(95, quality))
    if max_side <= 0 or mime == "image/gif":
        return blob, mime, ""
    try:
        from PIL import Image, ImageOps

        im = Image.open(io.BytesIO(blob))
        im = ImageOps.exif_transpose(im)
        w, h = im.size
        if not w or not h:
            return blob, mime, ""
        if max(w, h) <= max_side and len(blob) <= _MCP_IMAGE_COMPRESS_MIN_BYTES:
            return blob, mime, ""
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))  # 透明底垫白，转 JPEG 不丢内容
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        new_w, new_h = w, h
        if max(w, h) > max_side:
            ratio = max_side / float(max(w, h))
            new_w, new_h = max(1, int(w * ratio)), max(1, int(h * ratio))
            im = im.resize((new_w, new_h), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=True)
        out = buf.getvalue()
        if out and (new_w, new_h) == (w, h) and mime == "image/jpeg" and len(out) >= len(blob):
            return blob, mime, ""  # 没缩放、也没变小，就不折腾
        note = f"原图 {w}×{h}，已缩至 {new_w}×{new_h}（JPEG），{len(blob) // 1024}KB → {len(out) // 1024}KB"
        return out, "image/jpeg", note
    except Exception:  # noqa: BLE001 - 压缩失败按原图发，不影响检索
        return blob, mime, ""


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


def _attached_images(user_id: int, items: list[dict]) -> tuple[str, list[ImageContent]]:
    """把召回命中的图片块原图转成 MCP image content（按图去重、限量）。

    返回 (说明文本, image 列表)：说明文本列明每张图的顺序 / 文件名 / 图号 / img_key，
    与紧随其后的 image 块一一对应；格式不支持、原图缺失或超限的只列在「未附原图」里。
    当前 Token 关闭了「MCP 返回原图」时直接不附（不返回说明文本，只留检索结果 JSON）。
    """
    if not token_scope.current_mcp_images():
        return "", []
    seen: set[tuple[int, str]] = set()
    images: list[ImageContent] = []
    lines: list[str] = []
    skipped: list[str] = []
    for it in items:
        key = str(it.get("img_key") or "")
        doc_id = int(it.get("doc_id") or 0)
        if not key or (doc_id, key) in seen:
            continue
        seen.add((doc_id, key))
        label = str(it.get("filename") or f"doc#{doc_id}")
        m = _IMG_LABEL_RE.match(str(it.get("content") or ""))
        alt = m.group(1) if m else key
        if len(images) >= _MCP_MAX_IMAGES:
            skipped.append(f"{label} {alt}（超过单次 {_MCP_MAX_IMAGES} 张上限）")
            continue
        try:
            img = services.doc_image(user_id, doc_id, key)
        except HTTPException:  # 无读权限 / 文档已删除：按取不到处理，不影响检索结果
            img = None
        if not img:
            skipped.append(f"{label} {alt}（原图不可用）")
            continue
        mime = _MCP_IMAGE_MIMES.get(str(img.get("content_type") or "").lower())
        blob = img.get("blob") or b""
        if not mime:
            skipped.append(f"{label} {alt}（{img.get('content_type') or '未知格式'} 客户端不支持）")
            continue
        if not blob:
            skipped.append(f"{label} {alt}（原图不可用）")
            continue
        raw_size = len(blob)
        blob, mime, shrink_note = _shrink_image(blob, mime)
        if len(blob) > _MCP_MAX_IMAGE_BYTES:
            skipped.append(f"{label} {alt}（{raw_size // 1024} KB 超过单张上限）")
            continue
        images.append(ImageContent(type="image", data=base64.b64encode(blob).decode(), mimeType=mime))
        line = f"{len(images)}. {label} · {alt} · img_key={key}"
        if shrink_note:
            line += f"（{shrink_note}）"
        lines.append(line)
    if not images and not skipped:
        return "", []
    parts: list[str] = []
    if lines:
        parts.append("本次召回命中的图片块原图（按下列顺序附在本消息的 image 块里，可直接看图回答）：\n"
                     + "\n".join(lines))
    if skipped:
        parts.append("未附原图：" + "；".join(skipped))
    return "\n".join(parts), images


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
) -> CallToolResult:
    """对知识库做语义检索，返回相关片段、得分与出处（可选取重排序精排）。

    返回值：content 里第一块是检索结果 JSON（query / hit / items / interaction_id 等）；
    命中的图片块（items 里 img_key 非空，如 docx 内嵌截图）会把原图作为 image content（base64）附在后面
    （单次最多 4 张，按 items 里的顺序），前面的说明文本列明每张图对应的文件名、图号和 img_key，
    可以直接看图回答图片里的内容；长边超过 1600 的图会等比缩到 1600 并转 JPEG 再发（说明里注明缩放），
    格式不支持（非 png/jpeg/webp/gif）或超大的图只保留 OCR 文字。
    当前 API Token 若在 Token 管理中关闭了「MCP 返回原图」，则只返回检索结果 JSON（图片块只有 OCR 文字）。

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
    note, images = _attached_images(user["id"], result.get("items") or [])
    content: list[TextContent | ImageContent] = [
        TextContent(type="text", text=json.dumps(result, ensure_ascii=False))
    ]
    if note:
        content.append(TextContent(type="text", text=note))
    content.extend(images)
    return CallToolResult(content=content)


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
