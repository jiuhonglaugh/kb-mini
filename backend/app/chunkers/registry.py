"""切块器注册表：内置 + 文件插件 + 用户自定义规则插件，以及按格式推断。"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from .. import chunking
from .builtins_split import BUILTINS, FORMAT_DEFAULT

# 开发者插件目录：放入含 CHUNKER = {id,name,description,formats,split} 的 .py 文件即可
PLUGIN_DIR = Path(__file__).resolve().parent.parent / "chunker_plugins"


# ---------------- 自定义插件 ----------------
def _generic_split(value: str, is_regex: bool):
    """由"分隔符/正则"规则生成切块函数，不执行任意代码。"""
    def splitter(text: str, chunk_size: int, overlap: int) -> list[str]:
        text = text.replace("\r\n", "\n").strip()
        if not text:
            return []
        cs = max(50, chunk_size)
        if is_regex:
            try:
                parts = re.split(value, text) if value else [text]
            except re.error:
                parts = [text]
        else:
            parts = text.split(value) if value else [text]
        out: list[str] = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if len(part) <= cs:
                out.append(part)
            else:
                out.extend(chunking.split_text(part, cs, overlap))
        return out
    return splitter


def _custom_plugins(cfg: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in (cfg.get("chunker_plugins") or []):
        try:
            cid = p["id"]
            rule = p.get("rule", "regex")
            value = p.get("value", "")
            out[cid] = {
                "id": cid,
                "name": p.get("name", cid),
                "description": p.get("description", "自定义规则插件"),
                "formats": list(p.get("formats") or []),
                "builtin": False,
                "source": "custom",
                "rule": rule,
                "value": value,
                "split": _generic_split(value, rule == "regex"),
            }
        except Exception:  # noqa: BLE001
            continue
    return out


def _file_plugins() -> dict[str, dict]:
    """发现 chunker_plugins/*.py 中导出的 CHUNKER 字典。"""
    out: dict[str, dict] = {}
    if not PLUGIN_DIR.exists():
        return out
    for f in sorted(PLUGIN_DIR.glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location("kb_chunker_" + f.stem, f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            c = getattr(mod, "CHUNKER", None)
            if not c or not callable(c.get("split")):
                continue
            cid = c.get("id") or f.stem
            out[cid] = {
                "id": cid,
                "name": c.get("name", f.stem),
                "description": c.get("description", ""),
                "formats": list(c.get("formats") or []),
                "builtin": False,
                "source": "file",
                "split": c["split"],
            }
        except Exception:  # noqa: BLE001
            continue
    return out


def _all(cfg: dict) -> dict[str, dict]:
    reg: dict[str, dict] = {}
    for c in BUILTINS.values():
        reg[c["id"]] = {**c, "builtin": True, "source": "builtin"}
    for c in _file_plugins().values():  # 文件插件可覆盖内置（同名）
        reg[c["id"]] = c
    for c in _custom_plugins(cfg).values():  # 用户自定义优先级最高
        reg[c["id"]] = c
    return reg


def list_chunkers(cfg: dict) -> list[dict]:
    """给前端的切块器元数据（不含 split 函数）。"""
    items = []
    for c in _all(cfg).values():
        items.append({
            "id": c["id"],
            "name": c["name"],
            "description": c["description"],
            "formats": c.get("formats", []),
            "builtin": bool(c.get("builtin")),
            "source": c.get("source", "builtin"),
            "rule": c.get("rule"),
            "value": c.get("value"),
        })
    return items


def infer_chunker_id(filename: str, cfg: dict) -> str:
    """auto 模式下按文件后缀推断切块器 id。"""
    preferred = (cfg.get("chunker") or "auto")
    if preferred != "auto":
        reg = _all(cfg)
        if preferred in reg:
            return preferred
    suffix = Path(filename or "").suffix.lower()
    return FORMAT_DEFAULT.get(suffix, "text")


def _resolve_chunker(text, chunk_size, overlap, cfg, chunker_id, filename):
    """选出切块器并返回 (cid, blocks)。"""
    cfg = cfg or {}
    reg = _all(cfg)
    wanted = chunker_id if chunker_id else cfg.get("chunker", "auto")
    if not wanted or wanted == "auto":
        cid = infer_chunker_id(filename, cfg)
    elif wanted in reg:
        cid = wanted
    else:
        cid = infer_chunker_id(filename, cfg)
    chunker = reg.get(cid) or BUILTINS["text"]
    blocks = chunker["split"](text, chunk_size, overlap)
    return cid, blocks
