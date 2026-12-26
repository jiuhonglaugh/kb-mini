"""统一错误出口：任何失败都返回 JSON，不再把 500 的纯文本丢给前端。"""
from __future__ import annotations

from fastapi.responses import JSONResponse


async def _runtime_error_handler(request, exc: RuntimeError):
    """外部依赖（向量化 / LLM 等）调用失败 → 503，detail 直接说明是哪一步失败。

    embedding 层抛的是 RuntimeError("Embedding 服务调用失败: ...")，
    有些故障点没有单独包 try（上传、重建、检索等），在此统一兜住，避免变成 500。
    """
    msg = str(exc) or exc.__class__.__name__
    if len(msg) > 240:
        msg = msg[:240] + "…"
    print(f"[error] {request.method} {request.url.path} -> 503 {msg}")
    return JSONResponse(status_code=503, content={"detail": msg})


async def _unhandled_error_handler(request, exc: Exception):
    """兜底：未预料的异常也返回 JSON（含异常类型与简短原因），并写服务端日志便于排查。"""
    import traceback
    print(f"[error] {request.method} {request.url.path} -> 500 {exc.__class__.__name__}: {exc}")
    traceback.print_exc()
    detail = f"服务内部错误（{exc.__class__.__name__}）：{str(exc)[:160] or '无详细信息'}。请查看服务端日志获取堆栈"
    return JSONResponse(status_code=500, content={"detail": detail})
