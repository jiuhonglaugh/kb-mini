#!/bin/bash
# KB Mini fpk 生命周期脚本公共函数（会内联到各 cmd/* 脚本，避免安装早期依赖 target 目录）
# 所有持久化目录均通过 TRIM_* 变量定位，不写死 /volN 物理路径。

APP_CONTAINER="fnos-kb-mini"
APP_PROJECT="fnos-kb-mini"
SETTINGS_FILE="${TRIM_PKGETC:-}/settings.conf"
ENV_FILE="${TRIM_PKGETC:-}/kb.env"
COMPOSE_FILE="${TRIM_PKGETC:-}/docker-compose.yaml"
PKG_COMPOSE_FILE="${TRIM_APPDEST:-}/docker/docker-compose.yaml"
DATA_DIR="${TRIM_PKGVAR:-}/data"

fail() {
  if [ -n "${TRIM_TEMP_LOGFILE:-}" ]; then
    echo "KB Mini: $*" > "${TRIM_TEMP_LOGFILE}" 2>/dev/null || true
  fi
  echo "KB Mini: $*" >&2
  exit 1
}

require_env() {
  [ -n "${TRIM_PKGETC:-}" ] && [ -n "${TRIM_PKGVAR:-}" ] || fail "缺少飞牛运行环境 TRIM_PKGETC / TRIM_PKGVAR"
  command -v docker >/dev/null 2>&1 || fail "未找到 docker 命令，请确认 NAS 已启用 Docker"
}

kv_get() {
  # 从 settings.conf 读取指定键，不做 eval，避免密钥中的特殊字符引发注入
  local key="$1" line
  [ -f "$SETTINGS_FILE" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      "$key"=*) printf '%s' "${line#*=}"; return 0 ;;
    esac
  done < "$SETTINGS_FILE"
  return 0
}

kv_set() {
  # 覆写 settings.conf 中某个键；value 可含空格与特殊字符
  local key="$1" value="$2" tmp
  mkdir -p "${TRIM_PKGETC:-}" || fail "无法创建配置目录 ${TRIM_PKGETC:-}"
  tmp="${SETTINGS_FILE}.tmp.$$"
  [ -f "$SETTINGS_FILE" ] || : > "$SETTINGS_FILE"
  awk -v k="$key" '$0 !~ ("^" k "=") { print }' "$SETTINGS_FILE" > "$tmp"
  printf '%s=%s\n' "$key" "$value" >> "$tmp"
  mv "$tmp" "$SETTINGS_FILE"
}

validate_port() {
  local p="${1:-}"
  case "$p" in
    ''|*[!0-9]*) fail "端口必须为正整数（1-65535），当前填写：${p:-空}" ;;
  esac
  [ "$p" -ge 1 ] && [ "$p" -le 65535 ] || fail "端口超出范围（1-65535）：$p"
}

ensure_dirs() {
  mkdir -p "${TRIM_PKGETC:-}" "$DATA_DIR/config" "$DATA_DIR/uploads" "$DATA_DIR/backups" || fail "无法创建数据目录 $DATA_DIR"
}

gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    python3 -c "import secrets; print(secrets.token_hex(32))" 2>/dev/null || echo "CHANGE_ME_$(date +%s)"
  fi
}

write_env_and_compose() {
  local port image e_url e_key e_model q_url q_key q_model jwt
  port=$(kv_get PORT); port="${port:-8010}"
  image=$(kv_get IMAGE); image="${image:-zhujiuhong/kb-mini:latest}"
  e_url=$(kv_get EMBEDDING_BASE_URL)
  e_key=$(kv_get EMBEDDING_API_KEY)
  e_model=$(kv_get EMBEDDING_MODEL)
  q_url=$(kv_get QA_BASE_URL)
  q_key=$(kv_get QA_API_KEY)
  q_model=$(kv_get QA_MODEL)
  jwt=$(kv_get JWT_SECRET)
  if [ -z "$jwt" ]; then
    jwt=$(gen_secret)
    kv_set JWT_SECRET "$jwt"
  fi

  # 生成容器读取的 /app/backend/.env（只读挂载）
  {
    printf 'SERVER_PORT=%s\n' "$port"
    printf 'JWT_SECRET=%s\n' "$jwt"
    [ -n "$e_url" ]   && printf 'EMBEDDING_BASE_URL=%s\n' "$e_url"
    [ -n "$e_key" ]   && printf 'EMBEDDING_API_KEY=%s\n' "$e_key"
    [ -n "$e_model" ] && printf 'EMBEDDING_MODEL=%s\n' "$e_model"
    [ -n "$q_url" ]   && printf 'QA_BASE_URL=%s\n' "$q_url"
    [ -n "$q_key" ]   && printf 'QA_API_KEY=%s\n' "$q_key"
    [ -n "$q_model" ] && printf 'QA_MODEL=%s\n' "$q_model"
    printf 'KB_SERVE_FRONTEND=1\nKB_FRONTEND_DIST=/app/frontend/dist\n'
    # 飞牛桌面客户端用 iframe 打开应用，必须允许嵌入，否则会被安全头拦截成灰屏
    printf 'ALLOW_IFRAME_EMBED=1\n'
    # 来源 IP 防伪造（审核整改）：服务直接监听 0.0.0.0，不信任任何代理头。
    # 审计来源 IP 与登录失败限流一律取 TCP 直连对端地址，客户端自带的
    # X-Forwarded-For / X-Real-IP 不生效；未配置可信反向代理，白名单保持为空。
    printf 'TRUST_PROXY_HEADERS=false\nTRUSTED_PROXIES=\n'
  } > "$ENV_FILE"
  chmod 600 "$ENV_FILE" 2>/dev/null || true

  # 同时写入飞牛 docker-project 使用的 compose 文件与 etc 下的备份
  # 网络模式保留 host：审计日志 / 登录风控需要真实客户端 IP（bridge 端口映射下经 NAS 本机或
  #   反向代理的请求只能看到网桥网关地址）。安装向导会向用户说明用途与风险，明确同意后才继续安装。
  # 监听地址显式覆盖为 0.0.0.0（仅 IPv4）：镜像内 run.py 默认 host=None 双栈，在 host 网络下会
  #   同时监听 [::] 并把端口暴露到公网 IPv6；这里用 uvicorn 命令行覆盖启动，只绑 IPv4，不监听 IPv6。
  #   --no-proxy-headers 关闭 uvicorn 自带的代理头中间件（其默认会把 127.0.0.1 发来的
  #   X-Forwarded-For 当成真实客户端），来源 IP 只由应用层按 TRUST_PROXY_HEADERS 判定。
  local content
  content=$(cat <<EOF
services:
  kb-mini:
    image: ${image}
    container_name: ${APP_CONTAINER}
    network_mode: host
    environment:
      KB_DATA_DIR: /app/data
      KB_FRONTEND_DIST: /app/frontend/dist
      KB_SERVE_FRONTEND: "1"
      ALLOW_IFRAME_EMBED: "1"
      BACKUP_CONFIG: /app/data/config/config.json
      SERVER_PORT: "${port}"
      TRUST_PROXY_HEADERS: "false"
      TRUSTED_PROXIES: ""
    volumes:
      - ${ENV_FILE}:/app/backend/.env:ro
      - ${DATA_DIR}:/app/data
    command:
      - sh
      - -c
      - "mkdir -p /app/data/config /app/data/uploads /app/data/backups && exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${port} --no-server-header --no-proxy-headers"
    healthcheck:
      test: ["CMD-SHELL", "python -c \\"import urllib.request; urllib.request.urlopen('http://127.0.0.1:${port}/api/health', timeout=3)\\" || exit 1"]
      interval: 30s
      timeout: 5s
      start_period: 20s
      retries: 3
    restart: unless-stopped
EOF
)
  printf '%s\n' "$content" > "$COMPOSE_FILE"
  if [ -n "${TRIM_APPDEST:-}" ] && [ -d "${TRIM_APPDEST}/docker" ]; then
    printf '%s\n' "$content" > "$PKG_COMPOSE_FILE"
  fi
}

compose() {
  if docker compose version >/dev/null 2>&1; then
    docker compose -p "$APP_PROJECT" -f "$COMPOSE_FILE" "$@"
  elif command -v docker-compose >/dev/null 2>&1; then
    docker-compose -p "$APP_PROJECT" -f "$COMPOSE_FILE" "$@"
  else
    fail "未找到 docker compose，请确认 NAS 已安装 Docker Compose"
  fi
}

container_running() {
  local st
  st=$(docker inspect -f '{{.State.Running}}' "$APP_CONTAINER" 2>/dev/null || true)
  [ "$st" = "true" ]
}

stop_app() {
  [ -f "$COMPOSE_FILE" ] || return 0
  compose down --remove-orphans >/dev/null 2>&1 || true
}

start_app() {
  require_env
  validate_port "$(kv_get PORT)"
  ensure_dirs
  write_env_and_compose

  # 强制拉取配置中的镜像：NAS 上 latest 标签常被本地旧缓存占用，
  # 只执行 compose up -d 会继续跑旧镜像（表现为页面加载旧版前端 JS）。
  # 拉取失败仅提示，回退到本地已有镜像，避免断网时安装直接失败。
  local image
  image=$(kv_get IMAGE)
  image="${image:-zhujiuhong/kb-mini:latest}"
  if ! docker pull -q "$image" >/dev/null 2>&1; then
    echo "KB Mini: 拉取镜像 ${image} 失败，回退使用本地已有镜像" >&2
  fi

  compose up -d --force-recreate --remove-orphans || fail "容器启动失败，请查看 Docker 日志：docker logs ${APP_CONTAINER}"
  container_running || fail "容器未处于运行状态，请查看 Docker 日志：docker logs ${APP_CONTAINER}"
}
