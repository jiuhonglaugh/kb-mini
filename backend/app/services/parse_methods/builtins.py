"""内置解析模板：与前端 ChunkDev 的 PARSE_TEMPLATES 对齐，入库时由后端直接执行。

每条 (id, 名称, 支持类型, code)；file_path 由沙箱以 FILE_PATH 注入。
"""
from __future__ import annotations

_BUILTIN_PARSE_TEXT = '''# 通用文本解析：把文件原始字节按 UTF-8 解成文本
def parse(data, filename):
    return data.decode("utf-8", errors="replace")
'''
_BUILTIN_PARSE_GBK = '''# 中文文本：先试 utf-8，再退回 gb18030
def parse(data, filename):
    for enc in ("utf-8-sig", "gb18030", "big5"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("gb18030", errors="replace")
'''
_BUILTIN_PARSE_JSON = '''# JSON：解析后缩进美化
import json
def parse(data, filename):
    obj = json.loads(data.decode("utf-8", errors="replace"))
    return json.dumps(obj, ensure_ascii=False, indent=2)
'''
_BUILTIN_PARSE_CSV = '''# CSV：转成 Markdown 表格文本
import csv, io
def parse(data, filename):
    txt = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(txt)))
    if not rows: return ""
    head = "| " + " | ".join(rows[0]) + " |"
    sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
    body = ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\\n".join([head, sep] + body)
'''
_BUILTIN_PARSE_PDF = '''# PDF：逐页抽取文本，返回 (全文, page_spans) 保留页码
import pypdf
def parse(data, filename):
    reader = pypdf.PdfReader(FILE_PATH)
    parts, spans = [], []
    pos = 0
    for i, page in enumerate(reader.pages):
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        spans.append({"page": i + 1, "start": pos, "end": pos + len(t)})
        parts.append(t)
        pos += len(t) + 1
    return "\\n".join(parts), spans
'''
_BUILTIN_PARSE_DOCX = '''# Word：python-docx 抽段落，标题转 Markdown # 号
import docx
def parse(data, filename):
    d = docx.Document(FILE_PATH)
    lines = []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t: continue
        name = ((p.style.name if p.style else "") or "").lower()
        if name.startswith("heading") or name.startswith("标题"):
            try: lvl = int(name.split()[-1])
            except Exception: lvl = 1
            lines.append("#" * min(lvl, 6) + " " + t)
        else:
            lines.append(t)
    return "\\n".join(lines)
'''
_BUILTIN_PARSE_XLSX = '''# Excel：openpyxl 把每个工作表转成 Markdown 表格
import openpyxl
def parse(data, filename):
    wb = openpyxl.load_workbook(FILE_PATH, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
        if not rows: continue
        out.append("## " + ws.title)
        head = "| " + " | ".join("" if c is None else str(c) for c in rows[0]) + " |"
        sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
        body = ["| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in rows[1:]]
        out.extend([head, sep] + body)
        out.append("")
    return "\\n".join(out)
'''
_BUILTIN_PARSE_METHODS = [
    ("p_text", "通用文本解析", "txt", _BUILTIN_PARSE_TEXT),
    ("p_gbk", "中文 GBK 文本解析", "txt", _BUILTIN_PARSE_GBK),
    ("p_json", "JSON 美化输出", "json", _BUILTIN_PARSE_JSON),
    ("p_csv", "CSV 转 Markdown 表格", "csv", _BUILTIN_PARSE_CSV),
    ("p_pdf", "PDF 逐页解析（带页码）", "pdf", _BUILTIN_PARSE_PDF),
    ("p_docx", "Word 解析（保留标题层级）", "docx", _BUILTIN_PARSE_DOCX),
    ("p_xlsx", "Excel 转 Markdown 表格", "xlsx", _BUILTIN_PARSE_XLSX),
]


def _builtin_parse_out(mid: str, name: str, ftype: str, code: str) -> dict:
    return {
        "id": mid, "name": name, "types": [ftype],
        "code": code, "draft_code": code,
        "enabled": True, "is_builtin": True, "user_id": 0,
        "group_id": "__builtin__", "sort_order": 0, "updated_at": "",
        "scope": "builtin", "team_id": 0, "team_name": "", "can_edit": False,
    }
