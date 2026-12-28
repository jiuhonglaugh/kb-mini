"""后端启动脚本：端口统一从配置读取（默认 8010），避免与向量化服务的 8000 冲突。

host=None 让 asyncio 同时监听 IPv4（0.0.0.0）与 IPv6（[::]）双栈，
镜像 CMD 与飞牛 compose 的启动命令都统一走这个脚本。
"""
import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=None,
        port=settings.server_port,
        log_level="info",
        server_header=False,
    )
