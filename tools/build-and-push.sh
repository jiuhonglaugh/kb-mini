#!/bin/bash
# 本地一键构建并推送 KB Mini Docker 镜像（强制无缓存，确保前端重新构建）
# 用法：bash tools/build-and-push.sh [all|full|slim] [完整版 tag]
#   all（默认）：完整版 + 精简版都构建推送
#   full：完整版（含本地 OCR 推理），镜像 zhujiuhong/kb-mini:<tag>，tag 默认 latest
#   slim：精简版（无本地 OCR 推理，仅远程视觉 OCR 接口），镜像 zhujiuhong/kb-mini:slim
#   先执行：docker login
set -euo pipefail

cd "$(dirname "$0")/.."
MODE="${1:-all}"
TAG="${2:-latest}"

build_push() {
  local target="$1" image="$2"
  echo "==> 无缓存构建 ${image}（target=${target}）"
  docker build --no-cache --target "$target" -t "$image" .

  echo "==> 镜像内前端入口文件："
  docker run --rm --entrypoint sh "$image" -c 'grep -o "index-[A-Za-z0-9_-]*\.js" /app/frontend/dist/index.html'

  echo "==> 推送 ${image}"
  docker push "$image"
  echo "完成：${image}"
}

case "$MODE" in
  all)
    build_push full "zhujiuhong/kb-mini:${TAG}"
    build_push slim "zhujiuhong/kb-mini:slim"
    ;;
  full) build_push full "zhujiuhong/kb-mini:${TAG}" ;;
  slim) build_push slim "zhujiuhong/kb-mini:slim" ;;
  *) echo "未知模式：${MODE}（可选 all / full / slim）" >&2; exit 2 ;;
esac
