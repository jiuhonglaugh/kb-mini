"""解析沙箱：AST 静态扫描 + 子进程隔离超时运行。"""
from __future__ import annotations

import ast as _ast
import multiprocessing as _mp
import os as _os
import shutil as _shutil
import tempfile as _tempfile
import time as _time
import traceback as _traceback

from .sandbox import run_custom_parse

# 危险操作的 AST 判定表：操作 id -> (模块, 函数集合)
_WRITE_FUNCS = {"open", "writetext", "writebytes"}
_DELETE_FUNCS = {"remove", "unlink", "rmdir", "removedirs", "rmtree"}
_NET_MODULES = {"socket", "urllib", "http", "requests", "httpx", "aiohttp", "ftplib", "smtplib"}
_SUBPROCESS_FUNCS = {"system", "popen", "spawn", "spawnl", "spawnv", "exec", "execl", "execv", "call", "run", "Popen", "check_output", "check_call"}


def scan_parse_code(code: str, blocked_ops: list | None = None,
                    blocked_imports: list | None = None,
                    blocked_calls: list | None = None) -> list[dict]:
    """AST 静态扫描用户解析代码，返回违规列表 [{line, op, detail}]。

    只检查语法层面的显式调用；动态 getattr/字符串拼接等无法静态判定（本地可信场景可接受）。
    - blocked_ops：内置规则（file_write/file_delete/network/subprocess）。
    - blocked_imports：自定义禁止 import 的模块名（支持点号，如 os.path）。
    - blocked_calls：自定义禁止调用的函数/方法名（支持 'open'/'os.system' 形式）。
    """
    blocked = set(blocked_ops or [])
    blocked_imports = set(blocked_imports or [])
    blocked_calls = set(blocked_calls or [])
    violations: list[dict] = []
    if not blocked and not blocked_imports and not blocked_calls:
        return violations
    try:
        tree = _ast.parse(code or "")
    except SyntaxError as e:
        return [{"line": e.lineno or 0, "op": "syntax", "detail": f"语法错误：{e.msg}"}]
    except Exception:  # noqa: BLE001
        return []

    def _func_name(node):
        """把 func 节点还原成 'open' / 'os.remove' / 'Path.unlink' 之类。"""
        if isinstance(node, _ast.Name):
            return node.id, ""
        if isinstance(node, _ast.Attribute):
            attr = node.attr
            base = node.value
            if isinstance(base, _ast.Name):
                return attr, base.id
            if isinstance(base, _ast.Attribute):
                return attr, base.attr
            return attr, ""
        return "", ""

    def _module_blocked(full: str) -> str | None:
        """返回命中的禁止模块名（先全名后顶层），未命中返回 None。"""
        if not full:
            return None
        if full in blocked_imports:
            return full
        top = full.split(".")[0]
        if top in blocked_imports:
            return top
        return None

    for node in _ast.walk(tree):
        # import 检查：内置（联网/子进程）+ 自定义模块
        if isinstance(node, _ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if "network" in blocked and top in _NET_MODULES:
                    violations.append({"line": node.lineno, "op": "network", "detail": f"禁止联网：import {alias.name}"})
                if "subprocess" in blocked and top == "subprocess":
                    violations.append({"line": node.lineno, "op": "subprocess", "detail": "禁止起子进程：import subprocess"})
                hit = _module_blocked(alias.name)
                if hit:
                    violations.append({"line": node.lineno, "op": "blocked_import", "detail": f"禁止导入模块：import {alias.name}（命中 {hit}）"})
        elif isinstance(node, _ast.ImportFrom):
            top = (node.module or "").split(".")[0]
            if "network" in blocked and top in _NET_MODULES:
                violations.append({"line": node.lineno, "op": "network", "detail": f"禁止联网：from {node.module} import ..."})
            if "subprocess" in blocked and top == "subprocess":
                violations.append({"line": node.lineno, "op": "subprocess", "detail": "禁止起子进程：from subprocess import ..."})
            hit = _module_blocked(node.module or "")
            if hit:
                violations.append({"line": node.lineno, "op": "blocked_import", "detail": f"禁止导入模块：from {node.module} import ...（命中 {hit}）"})

        # 函数调用检查
        if isinstance(node, _ast.Call):
            name, owner = _func_name(node.func)
            low = name.lower()
            # 写文件：open(path, 'w'...)；或 Path.write_text/write_bytes
            if "file_write" in blocked:
                if name == "open" and not owner:
                    mode = "r"
                    if len(node.args) >= 2 and isinstance(node.args[1], _ast.Constant) and isinstance(node.args[1].value, str):
                        mode = node.args[1].value
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, _ast.Constant) and isinstance(kw.value.value, str):
                            mode = kw.value.value
                    if any(c in mode for c in ("w", "a", "x", "+")):
                        violations.append({"line": node.lineno, "op": "file_write", "detail": f"禁止写文件：open(..., '{mode}')"})
                elif low in ("writetext", "writebytes"):
                    violations.append({"line": node.lineno, "op": "file_write", "detail": f"禁止写文件：{owner}.{name}"})
            # 删文件
            if "file_delete" in blocked and low in _DELETE_FUNCS:
                violations.append({"line": node.lineno, "op": "file_delete", "detail": f"禁止删文件：{owner + '.' if owner else ''}{name}"})
            # 子进程：os.system/popen/spawn/exec，subprocess.*
            if "subprocess" in blocked:
                if owner == "os" and name in _SUBPROCESS_FUNCS:
                    violations.append({"line": node.lineno, "op": "subprocess", "detail": f"禁止起子进程：os.{name}"})
                if owner == "subprocess":
                    violations.append({"line": node.lineno, "op": "subprocess", "detail": f"禁止起子进程：subprocess.{name}"})
            # 自定义禁止调用：函数名或 owner.name 命中即拦截
            if blocked_calls:
                qualified = f"{owner}.{name}" if owner else name
                hit = name if name in blocked_calls else (qualified if qualified in blocked_calls else None)
                if hit:
                    violations.append({"line": node.lineno, "op": "blocked_call", "detail": f"禁止调用：{qualified}（命中 {hit}）"})
    return violations


def _parse_worker(conn, code: str, data: bytes, filename: str, max_chars: int,
                  allowed_packages: list | None, tmpdir: str):
    """子进程入口：在临时目录落盘文件并运行解析，通过 Pipe 回传结果。"""
    try:
        file_path = _os.path.join(tmpdir, filename or "upload.bin")
        with open(file_path, "wb") as f:
            f.write(data)
        # 确保文件真实落盘路径（防文件名带子目录）
        file_path = _os.path.realpath(file_path)
        # 先回一条就绪信号：Windows 上子进程冷启动（起解释器 + 导入模块）可能要好几秒，
        # 用户代码的超时只从就绪之后开始算，避免启动慢被误判成死循环。
        conn.send({"__ready__": True})
        res = run_custom_parse(code, data, filename, max_chars=max_chars,
                               allowed_packages=allowed_packages, file_path=file_path)
        conn.send(res)
    except Exception:  # noqa: BLE001
        conn.send({"text": "", "page_spans": [], "console": "", "error": _traceback.format_exc(limit=6), "elapsed_ms": 0})
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


def run_custom_parse_safe(code: str, data: bytes, filename: str = "", config: dict | None = None) -> dict:
    """带静态扫描 + 子进程超时的解析入口。config 见 sandbox_config.get()。

    返回在 run_custom_parse 结果基础上增加：violations（违规列表）、timed_out（bool）。
    """
    cfg = config or {}
    blocked = cfg.get("blocked_ops") or []
    blocked_imports = cfg.get("blocked_imports") or []
    blocked_calls = cfg.get("blocked_calls") or []
    allowed = cfg.get("allowed_packages")
    max_chars = int(cfg.get("max_output_chars") or 200000)
    timeout = max(1, int(cfg.get("timeout_sec") or 12))

    violations = scan_parse_code(code, blocked, blocked_imports, blocked_calls)
    if violations:
        lines = "\n".join(f"  第 {v['line']} 行：{v['detail']}" for v in violations[:20])
        return {
            "text": "", "page_spans": [], "console": "", "violations": violations, "timed_out": False,
            "error": f"静态检查未通过，检测到 {len(violations)} 处被禁操作：\n{lines}",
            "elapsed_ms": 0,
        }

    ctx = _mp.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=False)
    tmpdir = _tempfile.mkdtemp(prefix="parse_sandbox_")
    # 净化文件名，避免路径穿越
    safe_name = _os.path.basename(filename or "upload.bin") or "upload.bin"
    proc = ctx.Process(
        target=_parse_worker,
        args=(child_conn, code, data, safe_name, max_chars, allowed, tmpdir),
        daemon=True,
    )
    started = _time.perf_counter()
    result = None
    timed_out = False
    # 子进程启动预算（含 Windows 冷启动），与用户代码执行超时分开计
    ready_timeout = max(30, timeout)
    try:
        proc.start()
        # 第一步：等子进程就绪；第二步：从就绪开始按 timeout 等结果
        ready = False
        if parent_conn.poll(ready_timeout):
            try:
                first = parent_conn.recv()
            except EOFError:
                first = None
            if isinstance(first, dict) and first.get("__ready__"):
                ready = True
            else:
                result = first  # 兼容：旧协议直接回结果
        if ready:
            if parent_conn.poll(timeout):
                try:
                    result = parent_conn.recv()
                except EOFError:
                    result = None
            else:
                timed_out = True
        elif result is None and not proc.is_alive():
            result = {"text": "", "page_spans": [], "console": "", "error": "解析进程启动失败（子进程已退出）。", "elapsed_ms": 0}
        elif result is None:
            timed_out = True
        # 无论是否拿到结果，都要回收进程；超时则强制 kill
        if proc.is_alive():
            if timed_out:
                proc.terminate()
                proc.join(1)
                if proc.is_alive():
                    proc.kill()
            else:
                proc.join(2)  # 已拿到结果，给子进程一点时间正常收尾
                if proc.is_alive():
                    proc.terminate()
                    proc.join(1)
        if timed_out:
            elapsed = round((_time.perf_counter() - started) * 1000, 1)
            if ready:
                msg = f"解析超时（超过 {timeout} 秒未完成，已终止）。检查代码是否有死循环，或文件过大。"
            else:
                msg = f"解析进程启动超时（超过 {ready_timeout} 秒未就绪），请稍后重试或检查运行环境。"
            return {
                "text": "", "page_spans": [], "console": "", "violations": [], "timed_out": True,
                "error": msg,
                "elapsed_ms": elapsed,
            }
    except Exception:  # noqa: BLE001
        result = {"text": "", "page_spans": [], "console": "", "error": _traceback.format_exc(limit=6), "elapsed_ms": 0}
    finally:
        try:
            parent_conn.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            child_conn.close()
        except Exception:  # noqa: BLE001
            pass
        _shutil.rmtree(tmpdir, ignore_errors=True)

    if result is None:
        result = {"text": "", "page_spans": [], "console": "", "error": "解析进程未返回结果（可能已崩溃）。", "elapsed_ms": 0}
    result.setdefault("violations", [])
    result.setdefault("timed_out", False)
    return result
