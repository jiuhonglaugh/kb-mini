"""文档服务 / 索引：解析与切块方法选择（含自定义方法沙箱/回退）、向量化入库、受影响文档统计。"""
from __future__ import annotations

import json
from pathlib import Path

from ... import auth, chunkers, chunking, embedding, ocr, sandbox_config, token_scope, vectorstore
from ...database import get_db
from ..common import _cfg, _kb_embed_cfg, file_type_of, method_supports
from ..chunk_methods import get_chunk_method
from ..parse_methods import get_parse_method


def _resolve_and_run_parse(user_id: int, kb: dict, file_path: str, ftype: str,
                           parse_map_override: dict | None = None,
                           doc_id: int | None = None) -> tuple[str, list[dict], str, str]:
    """按文件类型选择解析方法并执行，返回 (text, page_spans, used, warning)。

    优先级：重建显式 parse_map > 知识库 parse_method_map > 内置解析。
    used 形如 "parse:custom:p_pdf" / "parse:builtin"，记入文档 chunker 字段；
    warning 为回退提示，累入 error/审计。自定义方法经安全沙箱执行；
    任何失败/违规/超时都回退内置解析，不中断入库。
    doc_id 传给内置解析：docx 内嵌图片要拼成指向本文档图片接口的 Markdown 图片。
    """
    warning = ""
    pm_map = kb.get("parse_method_map") or {}
    if isinstance(pm_map, str):
        try:
            pm_map = json.loads(pm_map or "{}")
        except Exception:  # noqa: BLE001
            pm_map = {}
    candidate = ""
    if parse_map_override:
        candidate = parse_map_override.get(ftype, "") or ""
    if not candidate:
        candidate = pm_map.get(ftype, "") or ""

    if candidate and candidate != "__system__":
        method = get_parse_method(user_id, candidate)
        if method and method.get("enabled") and (method.get("code") or "").strip():
            if method_supports(method, ftype):
                try:
                    data = Path(file_path).read_bytes()
                    cfg = sandbox_config.get()
                    res = chunkers.run_custom_parse_safe(
                        method["code"], data, Path(file_path).name, cfg
                    )
                    if res.get("violations"):
                        warning = f"解析方法「{method.get('name')}」被静态检查拦截，已回退内置解析"
                    elif res.get("timed_out"):
                        warning = f"解析方法「{method.get('name')}」执行超时，已回退内置解析"
                    elif res.get("error"):
                        err = str(res["error"]).strip().splitlines()
                        # traceback 最后一行才是异常摘要，避免整段堆栈塞进 error 字段
                        brief = next((ln.strip() for ln in reversed(err) if ln.strip()), "未知错误")
                        warning = f"解析方法「{method.get('name')}」执行失败，已回退内置解析：{brief[:120]}"
                    else:
                        text = res.get("text") or ""
                        spans = res.get("page_spans") or []
                        if not text.strip():
                            warning = f"解析方法「{method.get('name')}」未产出内容，已回退内置解析"
                        else:
                            return text, spans, f"custom:{method['id']}", ""
                except Exception as e:  # noqa: BLE001
                    warning = f"解析方法「{method.get('name')}」执行异常，已回退内置解析：{str(e)[:120]}"
            else:
                warning = f"解析方法「{method.get('name')}」不支持 .{ftype or '?'} 类型，已回退内置解析"

    text, page_spans = chunking.parse_document_with_pages(file_path, doc_id)
    return text, page_spans, "builtin", warning


def _index_document(user_id: int, kb_id: int, doc_id: int, file_path: str, kb: dict,
                    progress_cb=None, remove_blank_lines: bool = False,
                    method_id_override: str | None = None,
                    method_map_override: dict | None = None,
                    parse_map_override: dict | None = None,
                    stop_check=None) -> None:
    filename = Path(file_path).name
    ftype = file_type_of(filename)
    text, page_spans, parse_used, parse_warning = _resolve_and_run_parse(
        user_id, kb, file_path, ftype, parse_map_override, doc_id=doc_id
    )
    # 扫描页 / 图片：按默认 OCR 接口识别并回填文本（未配置 OCR 时原样返回）
    ocr_note = ""
    try:
        text, page_spans, ocr_note = ocr.apply_ocr(user_id, kb, file_path, ftype, text, page_spans)
    except ValueError as e:
        raise ValueError(str(e)) from e
    except Exception as e:  # noqa: BLE001
        ocr_note = f"OCR 未执行：{str(e)[:160]}"
    cs, ov = kb["chunk_size"], kb["chunk_overlap"]

    # 决定使用哪个切块方法（按文件类型）：
    #   重建显式 map（按类型） > 重建单值 override > 知识库按类型 map
    #   > 知识库旧单值 > 系统切块器
    method_note = parse_warning
    if ocr_note:
        method_note = (method_note + "；" + ocr_note) if method_note else ocr_note
    kb_map = kb.get("chunk_method_map") or {}
    if isinstance(kb_map, str):
        try:
            kb_map = json.loads(kb_map or "{}")
        except Exception:  # noqa: BLE001
            kb_map = {}
    candidate = ""
    if method_map_override:
        candidate = method_map_override.get(ftype, "") or ""
    if not candidate and method_id_override:
        candidate = method_id_override
    if not candidate:
        candidate = kb_map.get(ftype, "") or ""
    if not candidate:
        candidate = kb.get("chunk_method_id", "") or ""

    chosen = None
    if candidate and candidate != "__system__":
        m = get_chunk_method(user_id, candidate)
        if m and m.get("enabled") and (m.get("code") or "").strip():
            if method_supports(m, ftype):
                chosen = m
            else:
                cw = f"切块方法「{m.get('name')}」不支持 .{ftype or '?'} 类型文件，已回退系统默认切块器"
                method_note = (method_note + "；" + cw) if method_note else cw
    if chosen:
        detailed, used, warn = chunkers.split_detailed_custom(
            chosen["code"], text, cs, ov, filename=filename,
            page_spans=page_spans, remove_blank_lines=remove_blank_lines,
        )
        if warn or not detailed:
            # 失败回退：不中断入库，改用系统切块器，并记录提示
            cw = f"切块方法「{chosen.get('name')}」执行失败，已回退系统默认切块器：{warn}"
            method_note = (method_note + "；" + cw) if method_note else cw
            detailed, used = chunkers.split_detailed(
                text, cs, ov, _cfg(user_id), filename=filename,
                page_spans=page_spans, remove_blank_lines=remove_blank_lines,
            )
        else:
            used = f"custom:{chosen['id']}"
    else:
        detailed, used = chunkers.split_detailed(
            text, cs, ov, _cfg(user_id), filename=filename,
            page_spans=page_spans, remove_blank_lines=remove_blank_lines,
        )
    if not detailed:
        raise ValueError("文档无可切分内容")
    # docx：内嵌图片 → 独立的图片块（图内文字按行切成小块、带图号前缀、img_key 归组），
    # 正文里的图片占位只留 [图N]。图片不再和正文混在同一块，避免大图把单块撑大。
    if (ftype or "") in ("docx", "doc"):
        try:
            detailed, img_note = ocr.apply_docx_images(user_id, kb, file_path, detailed, chunk_size=cs)
        except Exception as e:  # noqa: BLE001
            img_note = f"内嵌图片识别未执行：{str(e)[:120]}"
        if img_note:
            method_note = (method_note + "；" + img_note) if method_note else img_note
    # chunker 字段同时记录解析方式与切块方式，便于排查
    used = f"parse:{parse_used}|" + used
    chunks = [d["content"] for d in detailed]
    metas = [
        {
            "char_start": d["char_start"], "char_end": d["char_end"],
            "page": d["page"], "heading_path": d["heading_path"],
            "img_key": d.get("img_key", ""),
        }
        for d in detailed
    ]
    # 解析/切块完成，通知进度（向量化占用大部分时间）
    if progress_cb:
        progress_cb(0, max(1, len(chunks)))
    ecfg, _prow = _kb_embed_cfg(user_id, kb)
    info = embedding.ensure_info(ecfg)
    vectors = embedding.embed(chunks, cfg=ecfg, progress_callback=progress_cb, stop_check=stop_check)
    fp = f"{info.model}|{info.dim}"
    with get_db() as conn:
        conn.execute("DELETE FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, user_id))
        vectorstore.insert_chunks(conn, user_id, kb_id, doc_id, chunks, vectors, metas=metas)
        err_note = ("⚠ " + method_note) if method_note else ""
        conn.execute(
            """UPDATE documents
               SET status='ready', file_path=?, chunk_count=?, chunker=?, error=?, embed_fingerprint=?
               WHERE id=? AND user_id=?""",
            (file_path, len(chunks), used, err_note, fp, doc_id, user_id),
        )
        # 只有全库所有 ready 文档都按当前向量指纹重建过，才把知识库标记为 ready；
        # 否则（换模型后只重建了部分文档）保持 reindex_required，避免混合向量空间被当成正常索引。
        # 指纹按「归一化模型名 + 维度」比较，兼容历史库里的 BAAI/xxx 与 xxx 两种写法
        ready_fps = [
            r[0] for r in conn.execute(
                """SELECT embed_fingerprint FROM documents
                   WHERE kb_id=? AND user_id=? AND status='ready'""",
                (kb_id, user_id),
            ).fetchall()
        ]
        stale = sum(1 for old_fp in ready_fps if not embedding.fingerprint_matches(old_fp, info))
        conn.execute(
            """UPDATE knowledge_bases
               SET embed_model=?, embed_dim=?, embed_url=?, index_status=?
               WHERE id=? AND user_id=?""",
            (info.model, info.dim, info.url, 'ready' if stale == 0 else 'reindex_required', kb_id, user_id),
        )
    if method_note:
        # 审计单独开连接，避免与上面的写入事务并发锁库
        auth.audit(user_id, token_scope.current_channel(), "chunk_method_fallback", f"doc={doc_id} {method_note[:200]}")


def affected_documents(user_id: int, method_id: str, kind: str = "chunk") -> dict:
    """某个切块/解析方法提交新代码后，找出受影响（还在用旧版本）的文档。

    命中规则（任一，仅统计可重建的 ready 文档）：
    - used：文档上次索引就是用这个方法跑的（chunker 标记里有 custom:<id>），产物是旧代码；
    - bound：按知识库当前绑定（按类型的 map，或旧单值字段）下次重建会用到这个方法。
    """
    kind = "parse" if kind == "parse" else "chunk"
    tag = f"custom:{method_id}"
    tbl = "parse_methods" if kind == "parse" else "chunk_methods"
    # 团队共享方法：受影响的是归属该团队的知识库里的文档；个人方法：统计该用户自己的文档
    with get_db() as conn:
        mrow = conn.execute(
            f"SELECT scope, team_id FROM {tbl} WHERE id=? AND scope='team' LIMIT 1", (method_id,)
        ).fetchone()
        team_id = int(mrow["team_id"]) if mrow else 0
        if team_id:
            rows = conn.execute(
                """SELECT d.id, d.kb_id, d.filename, d.status, d.chunk_count, d.chunker, d.file_path,
                          k.name AS kb_name, k.chunk_method_map, k.chunk_method_id, k.parse_method_map
                   FROM documents d JOIN knowledge_bases k ON k.id = d.kb_id
                   WHERE k.team_id=? ORDER BY d.kb_id ASC, d.id ASC""",
                (team_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT d.id, d.kb_id, d.filename, d.status, d.chunk_count, d.chunker, d.file_path,
                          k.name AS kb_name, k.chunk_method_map, k.chunk_method_id, k.parse_method_map
                   FROM documents d JOIN knowledge_bases k ON k.id = d.kb_id AND k.user_id = d.user_id
                   WHERE d.user_id=? ORDER BY d.kb_id ASC, d.id ASC""",
                (user_id,),
            ).fetchall()
    docs, used_n, bound_n = [], 0, 0
    for r in rows:
        d = dict(r)
        if d["status"] != "ready" or not d.get("file_path"):
            continue
        ftype = file_type_of(d["filename"])
        chunker = d.get("chunker") or ""
        parse_used, _, chunk_used = chunker.partition("|")
        if parse_used.startswith("parse:"):
            parse_used = parse_used[len("parse:"):]
        if kind == "parse":
            used = parse_used == tag
            try:
                pm = json.loads(d.get("parse_method_map") or "{}")
            except Exception:  # noqa: BLE001
                pm = {}
            bound = (pm.get(ftype) or "") == method_id
        else:
            used = chunk_used == tag
            try:
                km = json.loads(d.get("chunk_method_map") or "{}")
            except Exception:  # noqa: BLE001
                km = {}
            mapped = km.get(ftype) or ""
            bound = (mapped == method_id) if mapped else ((d.get("chunk_method_id") or "") == method_id)
        if not (used or bound):
            continue
        if used:
            used_n += 1
        else:
            bound_n += 1
        docs.append({
            "id": d["id"], "kb_id": d["kb_id"], "kb_name": d["kb_name"], "filename": d["filename"],
            "chunk_count": d["chunk_count"], "reason": "used" if used else "bound",
        })
    return {"total": len(docs), "used": used_n, "bound": bound_n, "documents": docs[:500]}
