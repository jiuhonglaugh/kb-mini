# ---------------------------------------------------------------------------
# KB Mini 知识库 —— 单镜像部署
# 阶段一：Node 构建 Vue 前端为静态文件
# 阶段二：Python 运行 FastAPI，同源托管 /api + /mcp + 前端静态页
#
# 配置策略：镜像内不含任何 .env / 密钥文件（.dockerignore 已排除）。
#   业务参数在运行时注入：compose 把宿主机 kb.env 只读挂到
#   /app/backend/.env，代码用 load_dotenv 读取。改参数改宿主机文件即可。
#   应用数据统一放 /app/data（数据库 / 上传 / 备份 / 备份配置），
#   由 compose 把宿主机 storage/ 挂到 /app/data 持久化。
#
# 构建：
#   docker build --build-arg REGISTRY=docker.io/library -t kb-mini:latest .
# ---------------------------------------------------------------------------
ARG REGISTRY=docker.m.daocloud.io/library

# ===== Stage 1: 构建前端 =====
FROM ${REGISTRY}/node:20-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


# ===== Stage 2: 运行环境 =====
FROM ${REGISTRY}/python:3.11-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    KB_SERVE_FRONTEND=1 \
    KB_FRONTEND_DIST=/app/frontend/dist \
    KB_DATA_DIR=/app/data \
    BACKUP_CONFIG=/app/data/config/config.json \
    SERVER_PORT=8010

WORKDIR /app

# 前端构建产物
COPY --from=frontend-builder /build/frontend/dist /app/frontend/dist

# 后端依赖（先拷 requirements 以利用层缓存）
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple

# 后端源码（.env、data 由 .dockerignore 排除，不会进镜像）
COPY backend/app /app/backend/app
COPY backend/run.py /app/backend/run.py

# 备份模块：admin_router 强依赖它，必须一起打包（仅用标准库 + httpx，无额外依赖）
COPY backup /app/backup

# 统一应用数据目录：数据库 / 上传 / 备份 / 备份配置，均由 compose 的 storage 卷持久化。
# 这里先建好目录结构；运行时 CMD 会再 mkdir 一次，保证宿主机 storage 为空时子目录也存在。
RUN mkdir -p /app/data/config /app/data/uploads /app/data/backups

WORKDIR /app/backend

EXPOSE 8010

# 健康检查：slim 镜像无 curl，直接用 python 标准库探测 /api/health
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/api/health', timeout=3)" || exit 1

# 启动时确保数据子目录存在（宿主机 storage 为空时也能直接跑），再 exec 启动服务。
# 端口固定 8010，与 EXPOSE、compose 的 ports 映射一致。
# 如需改端口，需同时改这里、EXPOSE 和 compose 的 ports。
CMD ["sh", "-c", "mkdir -p /app/data/config /app/data/uploads /app/data/backups && exec uvicorn app.main:app --host 0.0.0.0 --port 8010 --no-server-header"]
