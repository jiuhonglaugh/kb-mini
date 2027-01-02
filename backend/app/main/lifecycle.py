"""应用启动生命周期：数据库初始化、配置热加载、embedding 探测与调度器启停。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .. import embedding
from ..mcp_server import mcp

# 先创建 MCP 子应用（会惰性创建 session_manager）
mcp_asgi = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 自动安装到数据目录的 GPU 组件（onnx_gpu 用的 onnxruntime-gpu + CUDA 库）在导入 onnxruntime 之前挂上；
    # 放在最前面，保证后面任何 probe / 推理用的都是 GPU 版
    from .. import ocr
    ocr.activate_gpu_libs()
    from ..database import init_db
    init_db()
    # 加载管理员保存的设置并热更新到 settings（向量化地址等）
    from ..settings_store import load_saved_settings
    load_saved_settings()
    # 三层配置第二层：把管理员保存的「系统参数」热写入 settings 单例（.env 值降级为默认值），
    # 并打印一份最终生效值，替代人工逐个翻 .env。
    from ..runtime_config import load as load_runtime_config, log_effective
    load_runtime_config()
    log_effective()
    # 把系统级运行时配置（MCP 主机白名单 / DNS rebinding 开关）写入 SDK 传输安全对象。
    # 放在 init_db 之后，才能读到库里保存的覆盖值；之后管理员保存会即时再刷新一次。
    from ..mcp_server import refresh_security
    refresh_security()
    # 启动 embedding 探测：向量化服务可能比本服务晚就绪，失败时重试几次
    import asyncio
    info = None
    for attempt in range(1, 5):
        try:
            info = embedding.ensure_info()
            print(f"[embedding] model={info.model} dim={info.dim} style={info.style} url={info.url}")
            break
        except Exception as e:  # noqa: BLE001
            print(f"[embedding][WARN] 第 {attempt} 次探测失败：{str(e)[:120]}")
            if attempt < 4:
                await asyncio.sleep(2 * attempt)  # 2s/4s/6s 退避
    if info is None:
        print("[embedding][WARN] 探测暂未成功，将在首次使用前自动重试。")
    # 统一调度器：定时清理 + 定时备份 + 入库/重建/备份/清理共用的有界工作队列
    from .. import scheduler
    scheduler.start()
    print(f"[scheduler] 统一调度器已启动：workers={scheduler.MAX_WORKERS} tick={scheduler.TICK_SECONDS:g}s "
          f"backup_schedule={'on' if scheduler.backup_schedule_enabled() else 'off'}")
    try:
        async with mcp.session_manager.run():
            yield
    finally:
        scheduler.stop()
