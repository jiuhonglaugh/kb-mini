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
        # 关闭 uvicorn 自带的代理头中间件（默认会信任 127.0.0.1 发来的 X-Forwarded-For /
        # X-Forwarded-Proto 并改写 scope["client"] / scheme）。来源 IP 只由应用层
        # auth.network.resolve_ip 统一解析：默认不信任任何代理头，仅当显式配置
        # TRUST_PROXY_HEADERS + TRUSTED_PROXIES 且直连对端命中白名单时才采纳。
        proxy_headers=False,
    )
