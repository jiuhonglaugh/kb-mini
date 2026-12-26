"""受限沙箱：运行用户自定义切块 / 解析代码（白名单 builtins + 输出重定向 + 输出封顶）。"""
from __future__ import annotations

import builtins as _builtins
import contextlib as _contextlib
import io as _io
import json as _json
import math as _math
import re
import time as _time
import traceback as _traceback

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
_SAFE_MODULES = {"re": re, "math": _math, "json": _json}


# ---------------- 受限沙箱：运行用户自定义切块代码 ----------------
# 供「切块开发页」即时运行与「上传/重建入库」共用，逻辑保持一致。
def run_custom_split(code: str, text: str, chunk_size: int, overlap: int,
                     max_blocks: int = 2000, max_chars: int = 50000) -> dict:
    """在受限环境执行用户 split 代码，返回 {chunks, console, error, elapsed_ms}。

    白名单 builtins + re/math/json；输出重定向；块数量与单块长度封顶。
    纯计算、无文件/网络访问。
    """
    cs = max(1, int(chunk_size or 500))
    ov = max(0, int(overlap or 0))
    stdout, stderr = _io.StringIO(), _io.StringIO()
    console_lines, error, chunks = [], "", []
    started = _time.perf_counter()

    def _safe_import(name, *a, **kw):
        if name in _SAFE_MODULES:
            return _SAFE_MODULES[name]
        raise ImportError(f"沙箱不允许导入模块：{name}（仅支持 {', '.join(_SAFE_MODULES)}）")

    g = {"__builtins__": {**_SAFE_BUILTINS, "__import__": _safe_import}, "__name__": "__chunkdev__"}
    try:
        with _contextlib.redirect_stdout(stdout), _contextlib.redirect_stderr(stderr):
            exec(compile(code, "<custom-chunker>", "exec"), g)  # noqa: S102
            fn = g.get("split")
            ch = g.get("CHUNKER")
            if fn is None and isinstance(ch, dict):
                fn = ch.get("split")
            if not callable(fn):
                raise ValueError("请定义 split(text, chunk_size, overlap) 函数，或导出含 split 的 CHUNKER 字典。")
            result = fn(text, cs, ov)
            if result is None:
                result = []
            if isinstance(result, str):
                result = [result]
            for i, b in enumerate(result):
                if i >= max_blocks:
                    console_lines.append(f"[warn] 切块数量超过 {max_blocks}，已截断。")
                    break
                if not isinstance(b, str):
                    b = str(b)
                chunks.append(b[:max_chars] if len(b) > max_chars else b)
    except Exception:  # noqa: BLE001
        error = _traceback.format_exc(limit=6)
    elapsed_ms = round((_time.perf_counter() - started) * 1000, 1)

    if stdout.getvalue():
        console_lines.append(stdout.getvalue().rstrip("\n"))
    if stderr.getvalue():
        console_lines.append("[stderr] " + stderr.getvalue().rstrip("\n"))
    if error:
        console_lines.append("[error] " + error.rstrip("\n"))

    return {"chunks": chunks, "console": "\n".join(console_lines), "error": error, "elapsed_ms": elapsed_ms}


# ---------------- 受限沙箱：运行用户自定义解析代码 ----------------
# 供「切块开发页 · 自定义解析」即时运行。输入是文件原始字节，输出是全文文本。
# 解析阶段比切块更敏感（处理用户上传的原始字节），白名单刻意收紧：
# 仅 re/math/json 三个纯计算模块，不注入 pypdf/docx/io 等可触达文件或大对象的模块。
# 第一版用于"字节 -> 文本"的探索/清洗/结构化；复杂格式解析留待后续评估。
def run_custom_parse(code: str, data: bytes, filename: str = "",
                     max_chars: int = 200000, allowed_packages: list | None = None,
                     file_path: str = "") -> dict:
    """在受限环境执行用户 parse 代码，返回 {text, page_spans, console, error, elapsed_ms}。

    约定函数签名：parse(data, filename) -> str | (str, list[dict])
    - data：默认传 bytes；若配置放开了文件解析库，可传文件路径字符串（FILE_PATH）。
    - 返回 (text, page_spans)：同时给出每页字符区间（保留 PDF 页码定位）。
    output 文本长度封顶，避免一次解析把内存打满。

    allowed_packages：放行的顶层包名；None 时用内置安全集（re/math/json）。
    file_path：临时目录中待解析文件的绝对路径，通过 FILE_PATH 注入，并配有只读 open。
    """
    stdout, stderr = _io.StringIO(), _io.StringIO()
    console_lines, error = [], ""
    text, page_spans = "", []
    started = _time.perf_counter()

    import importlib as _importlib
    allowed = set(allowed_packages or [])

    def _safe_import(name, *a, **kw):
        top = name.split(".")[0]
        if top in _SAFE_MODULES:
            return _SAFE_MODULES[name] if name in _SAFE_MODULES else _importlib.import_module(name)
        if top in allowed:
            try:
                return _importlib.import_module(name)
            except Exception as e:  # noqa: BLE001
                raise ImportError(f"导入 {name} 失败：{e}")
        raise ImportError(f"沙箱不允许导入模块：{name}（放行列表：{', '.join(sorted(allowed | set(_SAFE_MODULES))) or '无'}）")

    g = {"__builtins__": {**_SAFE_BUILTINS, "__import__": _safe_import},
         "__name__": "__parsedev__"}

    # 受限 open：仅只读、仅允许访问临时目录（防止越权读文件）；写删由 AST 扫描拦截
    if file_path:
        import os as _os
        _tmp_dir = _os.path.dirname(_os.path.realpath(file_path))
        _real_open = _builtins.open

        def _restricted_open(f, mode="r", *a, **kw):
            if any(c in mode for c in ("w", "a", "x", "+")):
                raise PermissionError("沙箱禁止写文件（open 仅允许只读）")
            try:
                raw = _os.fspath(f)
            except TypeError:
                raise TypeError(f"open() 参数应为文件路径：{type(f).__name__}")
            if isinstance(raw, bytes):
                raw = _os.fsdecode(raw)
            # 相对文件名按临时目录解析：上传的文件就落在 <tmp>/<filename>，
            # 这样 open(filename) 与 open(FILE_PATH) 读到的都是本次上传的文件
            cand = raw if _os.path.isabs(raw) else _os.path.join(_tmp_dir, raw)
            rf = _os.path.realpath(cand)
            try:
                inside = _os.path.commonpath([rf, _tmp_dir]) == _tmp_dir
            except ValueError:
                # Windows 不同盘符、或绝对/相对混用时 commonpath 会抛 ValueError，按越权处理
                inside = False
            if not inside:
                raise PermissionError(
                    "沙箱只允许读取本次上传的临时文件：请用 open(FILE_PATH) 或 open(filename) 读取，"
                    f"不允许访问 {raw}"
                )
            # 文本模式未指定编码时默认 utf-8（Windows 默认是 GBK，会把 UTF-8 中文读成乱码/报错）
            if "b" not in mode and "encoding" not in kw:
                kw["encoding"] = "utf-8"
            return _real_open(rf, mode, *a, **kw)

        g["__builtins__"]["open"] = _restricted_open
        g["FILE_PATH"] = file_path
        g["FILE_NAME"] = filename
    try:
        with _contextlib.redirect_stdout(stdout), _contextlib.redirect_stderr(stderr):
            exec(compile(code, "<custom-parser>", "exec"), g)  # noqa: S102
            fn = g.get("parse")
            parser = g.get("PARSER")
            if fn is None and isinstance(parser, dict):
                fn = parser.get("parse")
            if not callable(fn):
                raise ValueError("请定义 parse(data, filename) 函数，或导出含 parse 的 PARSER 字典。")
            # 约定：parse(data, filename)；需要文件路径的库模板可直接用注入的全局 FILE_PATH
            result = fn(data, filename)
            if isinstance(result, tuple) and len(result) == 2:
                text, page_spans = result
            else:
                text = result
            if text is None:
                text = ""
            if not isinstance(text, str):
                text = str(text)
            if not isinstance(page_spans, list):
                page_spans = []
            page_spans = [s for s in page_spans if isinstance(s, dict)]
            if len(text) > max_chars:
                console_lines.append(f"[warn] 解析结果超过 {max_chars} 字符，已截断。")
                text = text[:max_chars]
    except Exception:  # noqa: BLE001
        error = _traceback.format_exc(limit=6)
    elapsed_ms = round((_time.perf_counter() - started) * 1000, 1)

    if stdout.getvalue():
        console_lines.append(stdout.getvalue().rstrip("\n"))
    if stderr.getvalue():
        console_lines.append("[stderr] " + stderr.getvalue().rstrip("\n"))
    if error:
        console_lines.append("[error] " + error.rstrip("\n"))
    if not error:
        console_lines.append(f"[done] 解析 {len(text)} 字符 · 耗时 {elapsed_ms} ms")

    return {
        "text": text,
        "page_spans": page_spans,
        "console": "\n".join(console_lines),
        "error": error,
        "elapsed_ms": elapsed_ms,
    }
