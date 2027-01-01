"""本地 OCR 的 GPU 环境体检脚本（只检查、不安装、不改环境）。

用法（在 backend 目录下）：
    python gpu_check.py          # 打印可读报告
    python gpu_check.py --json   # 输出 JSON，便于粘贴给其他人排查

默认后端依赖是 CPU 版 onnxruntime，本脚本会根据本机实际环境告诉你要装哪个版本、
还缺哪些运行库，按提示装完重启后端即可。
"""
from __future__ import annotations

import json
import sys


def main() -> int:
    args = sys.argv[1:]
    from app.ocr.gpu_env import probe, render_text

    report = probe()
    if "--json" in args:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
