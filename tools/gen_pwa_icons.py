"""从 pwa_icons.b64.json 还原 PWA 图标二进制文件。

仓库以文本形式保存图标数据，便于纯文本推送与审查。
在项目根目录执行：python tools/gen_pwa_icons.py
"""

import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).with_name("pwa_icons.b64.json")


def main():
    icons = json.loads(DATA.read_text(encoding="utf-8"))
    for rel, b64 in icons.items():
        target = ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(b64))
        print("wrote", rel)


if __name__ == "__main__":
    main()
