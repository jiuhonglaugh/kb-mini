"""切块开发沙箱：允许用户在代码框里编写 split(text, chunk_size, overlap) 逻辑并即时运行。

安全：本地单人应用，仍做基础沙箱——白名单 builtins（去掉文件/网络/import），
只注入 re / math / json 等纯计算模块；输出重定向到 console；结果做数量与长度上限。
"""
from __future__ import annotations

import builtins as _builtins
import contextlib
import io
import json as _json
import math as _math
import re as _re
import time
import traceback

from fastapi import Depends

from ... import auth, chunkers, sandbox_config
from ...database import get_db
from ...schemas import ChunkDevIn, ParseDevIn
from .common import router

_SAFE_BUILTINS = {
    name: getattr(_builtins, name)
    for name in (
        "abs", "all", "any", "bool", "bytes", "chr", "dict", "divmod", "enumerate",
        "filter", "float", "format", "frozenset", "int", "isinstance", "issubclass",
        "iter", "len", "list", "map", "max", "min", "next", "ord", "pow", "range",
        "repr", "reversed", "round", "set", "slice", "sorted", "str", "sum", "tuple",
        "type", "zip", "True", "False", "None", "print", "Exception", "ValueError",
        "TypeError", "IndexError", "KeyError", "StopIteration",
    )
    if hasattr(_builtins, name)
}
_SAFE_MODULES = {"re": _re, "math": _math, "json": _json}


@router.get("/chunk-dev/references")
def chunk_dev_references(chunker: str = "", user=Depends(auth.current_user)):
    """查询当前用户下有多少文档切块引用了指定切块器（按知识库分组）。

    供「切块开发」页在删除/禁用切块方法前做引用检查，数据来自 documents.chunker。
    """
    chunker = (chunker or "").strip()
    if not chunker:
        return {"chunker": chunker, "total": 0, "kbs": []}
    with get_db() as conn:
        rows = conn.execute(
            """SELECT d.id AS doc_id, d.filename, d.kb_id, k.name AS kb_name
               FROM documents d JOIN knowledge_bases k ON k.id = d.kb_id
               WHERE d.user_id=? AND d.chunker=? AND d.status='ready'
               ORDER BY k.name, d.filename""",
            (user["id"], chunker),
        ).fetchall()
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r["kb_name"], []).append(r["filename"])
    return {
        "chunker": chunker,
        "total": len(rows),
        "kbs": [{"name": k, "docs": v} for k, v in grouped.items()],
    }


@router.post("/chunk-dev/run")
def chunk_dev_run(payload: ChunkDevIn, user=Depends(auth.current_user)):
    """在受限环境运行用户编写的切块代码，返回切块结果与 console 输出。"""
    code = payload.code or ""
    text = payload.text or ""
    cs = max(1, int(payload.chunk_size or 500))
    ov = max(0, int(payload.chunk_overlap or 0))
    stdout = io.StringIO()
    stderr = io.StringIO()
    console_lines: list[str] = []
    error = ""
    chunks: list[str] = []
    started = time.perf_counter()

    def _safe_import(name, *a, **kw):
        if name in _SAFE_MODULES:
            return _SAFE_MODULES[name]
        raise ImportError(f"沙箱不允许导入模块：{name}（仅支持 {', '.join(_SAFE_MODULES)}）")

    sandbox_globals = {
        "__builtins__": {**_SAFE_BUILTINS, "__import__": _safe_import},
        "__name__": "__chunkdev__",
    }
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(compile(code, "<chunk-dev>", "exec"), sandbox_globals)  # noqa: S102
            fn = sandbox_globals.get("split")
            # 兼容导出 CHUNKER = {...} 的写法
            ch = sandbox_globals.get("CHUNKER")
            if fn is None and isinstance(ch, dict):
                fn = ch.get("split")
            if not callable(fn):
                raise ValueError("请在代码中定义 split(text, chunk_size, overlap) 函数，或导出含 split 的 CHUNKER 字典。")
            result = fn(text, cs, ov)
            if result is None:
                result = []
            if isinstance(result, str):
                result = [result]
            for i, b in enumerate(result):
                if i >= 500:
                    console_lines.append("[warn] 切块数量超过 500，已截断。")
                    break
                if not isinstance(b, str):
                    b = str(b)
                chunks.append(b[:20000] if len(b) > 20000 else b)
    except Exception:  # noqa: BLE001
        error = traceback.format_exc(limit=6)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    out = stdout.getvalue()
    err = stderr.getvalue()
    if out:
        console_lines.append(out.rstrip("\n"))
    if err:
        console_lines.append("[stderr] " + err.rstrip("\n"))
    if error:
        console_lines.append("[error] " + error.rstrip("\n"))
    if not error:
        console_lines.append(f"[done] 切块 {len(chunks)} 块 · 耗时 {elapsed_ms} ms")

    auth.audit(user["id"], "web", "chunk_dev_run", f"len={len(text)} out={len(chunks)} err={bool(error)}")
    return {
        "chunks": chunks,
        "count": len(chunks),
        "console": "\n".join(console_lines),
        "error": error,
        "elapsed_ms": elapsed_ms,
        "chunk_size": cs,
        "chunk_overlap": ov,
    }


@router.post("/chunk-dev/parse-run")
def chunk_dev_parse_run(payload: ParseDevIn, user=Depends(auth.current_user)):
    """在受限环境运行用户编写的解析代码，把上传文件字节解析成全文文本。"""
    import base64
    code = payload.code or ""
    filename = payload.filename or ""
    try:
        data = base64.b64decode(payload.file_b64 or "")
    except Exception:  # noqa: BLE001
        data = b""
    cfg = sandbox_config.get()
    res = chunkers.run_custom_parse_safe(code, data, filename, cfg)
    auth.audit(user["id"], "web", "chunk_dev_parse_run",
               f"file={filename[:80]} bytes={len(data)} out={len(res.get('text', ''))} err={bool(res.get('error'))} "
               f"viol={len(res.get('violations', []))} timeout={res.get('timed_out', False)}")
    return res
