"""内置切块方法（系统提供，全用户可见、只读）。

每种文件类型内置一种切块方法，作为代码常量随列表返回，不入库、不属于任何用户，
因此天然对所有用户可见且不可被某个用户编辑/删除。用户自建方法仍按 user_id 隔离。
"""
from __future__ import annotations

_BUILTIN_GENERAL = r'''import re

def split(text, chunk_size, overlap):
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    size = max(50, chunk_size)
    step = max(1, size - overlap)
    out, buf = [], ""
    for para in re.split(r"\n\s*\n+", text):
        para = para.strip()
        if not para:
            continue
        if len(para) > size:
            if buf:
                out.append(buf); buf = ""
            for i in range(0, len(para), step):
                out.append(para[i:i + size])
            continue
        cand = para if not buf else buf + "\n\n" + para
        if len(cand) <= size:
            buf = cand
        else:
            out.append(buf)
            buf = para
    if buf:
        out.append(buf)
    return out
'''

_BUILTIN_MD = r'''import re

def split(text, chunk_size, overlap):
    parts = re.split(r"(?m)^(?=#{1,6} )", text)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(p) > chunk_size * 2:
            for i in range(0, len(p), max(1, chunk_size - overlap)):
                out.append(p[i:i + chunk_size])
        else:
            out.append(p)
    return out or ([text.strip()] if text.strip() else [])
'''

_BUILTIN_JSON = r'''import json

def split(text, chunk_size, overlap):
    try:
        obj = json.loads(text)
    except Exception:
        return [text.strip()] if text.strip() else []
    if isinstance(obj, list):
        return [json.dumps(x, ensure_ascii=False, indent=2) for x in obj]
    return [json.dumps(obj, ensure_ascii=False, indent=2)]
'''

_BUILTIN_CSV = r'''def split(text, chunk_size, overlap):
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    head = lines[0]
    out, buf, size = [], [], 0
    for line in lines[1:]:
        buf.append(line); size += len(line)
        if size >= chunk_size:
            out.append(head + "\n" + "\n".join(buf)); buf, size = [], 0
    if buf:
        out.append(head + "\n" + "\n".join(buf))
    return out
'''

_BUILTIN_LOG = r'''def split(text, chunk_size, overlap):
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    out, buf, size = [], [], 0
    for line in lines:
        buf.append(line); size += len(line)
        if size >= chunk_size:
            out.append("\n".join(buf)); buf, size = [], 0
    if buf:
        out.append("\n".join(buf))
    return out
'''

# (id, 名称, 类型, code)。docx/pdf/html/xml/yaml 走通用段落切块。
_BUILTIN_METHODS = [
    ("builtin_txt",  "内置·通用段落切块",   "txt",  _BUILTIN_GENERAL),
    ("builtin_md",   "内置·Markdown 标题切块", "md", _BUILTIN_MD),
    ("builtin_json", "内置·JSON 结构切块",  "json", _BUILTIN_JSON),
    ("builtin_csv",  "内置·CSV 按行切块",   "csv",  _BUILTIN_CSV),
    ("builtin_log",  "内置·日志按行切块",   "log",  _BUILTIN_LOG),
    ("builtin_docx", "内置·Word 段落切块",  "docx", _BUILTIN_GENERAL),
    ("builtin_pdf",  "内置·PDF 段落切块",   "pdf",  _BUILTIN_GENERAL),
    ("builtin_html", "内置·HTML 段落切块",  "html", _BUILTIN_GENERAL),
    ("builtin_xml",  "内置·XML 段落切块",   "xml",  _BUILTIN_GENERAL),
    ("builtin_yaml", "内置·YAML 段落切块",  "yaml", _BUILTIN_GENERAL),
]
BUILTIN_METHOD_IDS = {m[0] for m in _BUILTIN_METHODS}


def _builtin_out(mid: str, name: str, ftype: str, code: str) -> dict:
    """把内置方法常量整理成与用户方法一致的出参结构。"""
    return {
        "id": mid, "name": name, "types": [ftype],
        "code": code, "draft_code": code,
        "enabled": True, "is_builtin": True, "user_id": 0,
        "chunker_id": "text", "updated_at": "",
        "group_id": "__builtin__", "sort_order": 0,
        "scope": "builtin", "team_id": 0, "team_name": "", "can_edit": False,
    }
