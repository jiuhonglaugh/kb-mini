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

# 包名取 manifest 里的 appname，版本号取 manifest 里的 version
APPNAME="$(sed -n 's/^appname=\"\?\([^\"]*\)\"\?$/\1/p' kb-mini/manifest | head -1)"
VERSION="$(sed -n 's/^version=\"\?\([^\"]*\)\"\?$/\1/p' kb-mini/manifest | head -1)"
if [ -z "$APPNAME" ]; then echo "无法从 kb-mini/manifest 读取 appname" >&2; exit 1; fi
if [ -z "$VERSION" ]; then echo "无法从 kb-mini/manifest 读取 version" >&2; exit 1; fi

find kb-mini -name ".DS_Store" -delete
# 使用已导入的开发者证书签名（fnpack cert import -key ... -crt ...）；本地调试免签可临时加 --nosign
./fnpack.exe build -d ./kb-mini

# fnpack 固定产出 <appname>.fpk，这里统一改名为带版本号的 <appname>_<version>.fpk
# （如 cn.kb.mini_1.0.3.fpk）：不同版本不再同名覆盖，提交审核 / 发 Release 时一眼可辨版本。
if [ ! -f "${APPNAME}.fpk" ]; then echo "未找到 fnpack 产物 ${APPNAME}.fpk" >&2; exit 1; fi
FPK="${APPNAME}_${VERSION}.fpk"
mv -f "${APPNAME}.fpk" "$FPK"

# Windows 下 fnpack 不会保留可执行位，这里仅补写外层 cmd/* 的 0755 权限。
# 注意：不要改动 app.tgz 等任何文件内容，否则 META-INF/checksums.json 与签名会失效。
export FPK
python -c "
import os, tarfile, io
fpk = os.environ['FPK']
with tarfile.open(fpk) as t:
    members = [(m, t.extractfile(m).read() if m.isfile() else None) for m in t.getmembers()]
with tarfile.open(fpk, 'w:gz') as out:
    for m, d in members:
        if m.name.startswith('cmd/') and m.isfile(): m.mode = 0o755
        out.addfile(m, io.BytesIO(d) if d is not None else None)
"
echo "完成：$HERE/$FPK"
