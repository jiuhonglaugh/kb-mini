#!/bin/bash
# 重新构建 KB Mini 飞牛 fpk 安装包
# 用法：在 Windows Git Bash 下直接执行 bash fnos/build-fpk.sh
# Linux 上把 fnpack.exe 换成对应平台的 fnpack 即可。
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [ ! -f ./fnpack.exe ]; then
  echo "下载 fnpack 1.3.4 ..."
  curl -fL "https://static2.fnnas.com/fnpack/fnpack-1.3.4-windows-amd64" -o ./fnpack.exe
  chmod +x ./fnpack.exe
fi

find kb-mini -name ".DS_Store" -delete
./fnpack.exe build --nosign -d ./kb-mini

# Windows 下 fnpack 不会保留可执行位，这里补写 cmd/* 与 app/common.sh 的 0755 权限
python -c "
import tarfile, io
with tarfile.open('kb-mini.fpk') as t:
    app = t.extractfile('app.tgz').read()
    members = [(m, t.extractfile(m).read() if m.isfile() else None) for m in t.getmembers()]
at = tarfile.open(fileobj=io.BytesIO(app), mode='r:gz')
items = []
for m in at.getmembers():
    d = at.extractfile(m).read() if m.isfile() else None
    if m.name == 'common.sh': m.mode = 0o755
    items.append((m, d))
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode='w:gz') as out:
    for m, d in items: out.addfile(m, io.BytesIO(d) if d is not None else None)
new_app = buf.getvalue()
with tarfile.open('kb-mini.fpk', 'w:gz') as out:
    for m, d in members:
        if m.name == 'app.tgz': m.size = len(new_app); d = new_app
        if m.name.startswith('cmd/') and m.isfile(): m.mode = 0o755
        out.addfile(m, io.BytesIO(d) if d is not None else None)
"
echo "完成：$HERE/kb-mini.fpk"
