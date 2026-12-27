#!/bin/bash
# 本地一键构建并推送 KB Mini Docker 镜像（强制无缓存，确保前端重新构建）
# 用法：bash tools/build-and-push.sh [tag]
#   先执行：docker login
set -euo pipefail

cd "$(dirname "$0")/.."
TAG="${1:-latest}"
IMAGE="zhujiuhong/kb-mini:${TAG}"

echo "==> 无缓存构建 ${IMAGE}"
docker build --no-cache --build-arg REGISTRY=docker.io/library -t "$IMAGE" .

echo "==> 镜像内前端入口文件："
docker run --rm --entrypoint sh "$IMAGE" -c 'grep -o "index-[A-Za-z0-9_-]*\.js" /app/frontend/dist/index.html'

echo "==> 推送 ${IMAGE}"
docker push "$IMAGE"
echo "完成：${IMAGE}"
