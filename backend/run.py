"""后端启动脚本：端口统一从配置读取（默认 8010），避免与向量化服务的 8000 冲突。"""
import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.server_port,
        log_level="info",
        server_header=False,
    )
