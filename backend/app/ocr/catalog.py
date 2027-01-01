"""OCR 本地模型清单：只列出已验证可用的模型（PP-OCR 系列 ONNX 权重）。

镜像内不内置任何权重文件，用户选中模型后按这里的 URL 下载（默认 ModelScope 源，
国内可直连），下载完成做大小 + SHA-256 校验后落盘到 DATA_DIR/models/ocr/<id>/。

每个模型由若干文件组成：
- det.onnx  文本检测
- rec.onnx  文本识别
- cls.onnx  文本方向分类（可选，PP-OCRv5 及更早）
- dict.txt  识别字符集（rec 解码必需）

files[].role 标出文件用途，供后续推理层按角色加载；
family / variant 记录模型谱系，推理层据此选择对应的前后处理参数。
"""
from __future__ import annotations

_MODEL_TAG = "v3.10.0"
_BASE = f"https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/{_MODEL_TAG}"

# 权重文件来源：PaddleOCR 官方模型（Apache-2.0），经 RapidOCR 转为 ONNX 并托管在 ModelScope
MODELS: list[dict] = [
    {
        "id": "ppocrv6-tiny",
        "name": "PP-OCRv6 Tiny · 极速",
        "tier": "极速",
        "family": "PP-OCRv6",
        "variant": "tiny",
        "recommended": True,
        "langs": ["简体中文", "英文", "数字/符号"],
        "desc": "检测与识别都用 tiny 小模型，体积最小、速度最快，低功耗 NAS 上单页约 1~2 秒，适合绝大多数中英文扫描件。",
        "files": [
            {
                "role": "det", "name": "det.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv6/det/PP-OCRv6_det_tiny.onnx",
                "sha256": "f42c0fbd294d95eac1a550e131b277dac97462c8025fa4b6c3cec1b7894bd3d5",
                "size": 1829618,
            },
            {
                "role": "rec", "name": "rec.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv6/rec/PP-OCRv6_rec_tiny.onnx",
                "sha256": "e16e242de5937ad92609223f19bc2aff3727ee40b095f996907c24749bad251b",
                "size": 4489813,
            },
            {
                "role": "dict", "name": "dict.txt",
                "url": f"{_BASE}/paddle/PP-OCRv6/rec/PP-OCRv6_rec_tiny/ppocrv6_tiny_dict.txt",
                "sha256": "c5cbe34ef40c29c4df07ed012bf96569cb69a2d2a01a07027e9f13cb832bd9cd",
                "size": 27156,
            },
        ],
    },
    {
        "id": "ppocrv6-small",
        "name": "PP-OCRv6 Small · 均衡",
        "tier": "均衡",
        "family": "PP-OCRv6",
        "variant": "small",
        "recommended": False,
        "langs": ["简体中文", "英文", "数字/符号"],
        "desc": "检测与识别均为 small 模型，小字、密集排版和复杂版式更准，速度比 Tiny 慢 2~3 倍，适合合同/票据这类精度优先的文档。",
        "files": [
            {
                "role": "det", "name": "det.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv6/det/PP-OCRv6_det_small.onnx",
                "sha256": "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
                "size": 9929594,
            },
            {
                "role": "rec", "name": "rec.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx",
                "sha256": "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
                "size": 21234383,
            },
            {
                "role": "dict", "name": "dict.txt",
                "url": f"{_BASE}/paddle/PP-OCRv6/rec/PP-OCRv6_rec_small/ppocrv6_dict.txt",
                "sha256": "b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d",
                "size": 74947,
            },
        ],
    },
    {
        "id": "ppocrv5-mobile",
        "name": "PP-OCRv5 Mobile · 经典轻量",
        "tier": "轻量",
        "family": "PP-OCRv5",
        "variant": "mobile",
        "recommended": False,
        "langs": ["简体中文", "英文", "数字/符号"],
        "desc": "PP-OCRv5 移动端检测 + 识别 + 方向分类模型，中文识别成熟稳定；带方向分类可纠正倒置/旋转的扫描页。",
        "files": [
            {
                "role": "det", "name": "det.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/det/ch_PP-OCRv5_det_mobile.onnx",
                "sha256": "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
                "size": 4819576,
            },
            {
                "role": "rec", "name": "rec.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/rec/ch_PP-OCRv5_rec_mobile.onnx",
                "sha256": "5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5",
                "size": 16631306,
            },
            {
                "role": "cls", "name": "cls.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/cls/ch_PP-LCNet_x0_25_textline_ori_cls_mobile.onnx",
                "sha256": "54379ae5174d026780215fc748a7f31910dee36818e63d49e17dc598ecc82df7",
                "size": 1018508,
            },
            {
                "role": "dict", "name": "dict.txt",
                "url": f"{_BASE}/paddle/PP-OCRv5/rec/ch_PP-OCRv5_rec_mobile/ppocrv5_dict.txt",
                "sha256": "d1979e9f794c464c0d2e0b70a7fe14dd978e9dc644c0e71f14158cdf8342af1b",
                "size": 74012,
            },
        ],
    },
    {
        "id": "ppocrv5-server",
        "name": "PP-OCRv5 Server · 高精度",
        "tier": "高精度",
        "family": "PP-OCRv5",
        "variant": "server",
        "recommended": False,
        "langs": ["简体中文", "英文", "数字/符号"],
        "desc": "PP-OCRv5 服务端大模型，精度最高，但体积约 170 MB、CPU 占用和耗时都明显更高；适合批量离线识别或对准确率要求很高的场景。",
        "files": [
            {
                "role": "det", "name": "det.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/det/ch_PP-OCRv5_det_server.onnx",
                "sha256": "0f8846b1d4bba223a2a2f9d9b44022fbc22cc019051a602b41a7fda9667e4cad",
                "size": 88118768,
            },
            {
                "role": "rec", "name": "rec.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/rec/ch_PP-OCRv5_rec_server.onnx",
                "sha256": "e09385400eaaaef34ceff54aeb7c4f0f1fe014c27fa8b9905d4709b65746562a",
                "size": 84577022,
            },
            {
                "role": "cls", "name": "cls.onnx",
                "url": f"{_BASE}/onnx/PP-OCRv5/cls/ch_PP-LCNet_x1_0_textline_ori_cls_server.onnx",
                "sha256": "7d3c02ef6c7da8ae08b4347cc7695b2081aae68c325d64375724ecf39c99e743",
                "size": 6776876,
            },
            {
                "role": "dict", "name": "dict.txt",
                "url": f"{_BASE}/paddle/PP-OCRv5/rec/ch_PP-OCRv5_rec_server/ppocrv5_dict.txt",
                "sha256": "d1979e9f794c464c0d2e0b70a7fe14dd978e9dc644c0e71f14158cdf8342af1b",
                "size": 74012,
            },
        ],
    },
]

_BY_ID = {m["id"]: m for m in MODELS}

# 对外展示的模型总大小 = 各文件大小之和
for _m in MODELS:
    _m["total_size"] = sum(int(f.get("size") or 0) for f in _m["files"])


def get_model(model_id: str) -> dict | None:
    """按 id 取模型定义；不存在返回 None。"""
    return _BY_ID.get(str(model_id or "").strip())


def list_public() -> list[dict]:
    """模型清单的公开字段（不含内部下载直链，前端只需要元信息）。"""
    out = []
    for m in MODELS:
        out.append({
            "id": m["id"],
            "name": m["name"],
            "tier": m["tier"],
            "family": m["family"],
            "variant": m["variant"],
            "recommended": bool(m.get("recommended")),
            "langs": list(m.get("langs") or []),
            "desc": m["desc"],
            "total_size": m["total_size"],
            "files_count": len(m["files"]),
        })
    return out
