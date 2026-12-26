// 解析 / 切块方法的 Python 代码模板与内置解析类型（纯数据，无副作用）
// 从 views/ChunkDev.vue 抽出；模板内容即内置方法的初始代码，修改前请确认入库/切块沙箱接口约定

export const TEMPLATE = `# 切块函数：返回字符串列表
# 参数: text 原文, chunk_size 目标长度, overlap 重叠长度
import re

def split(text, chunk_size, overlap):
    text = text.replace("\\r\\n", "\\n").strip()
    if not text:
        return []
    size = max(50, chunk_size)
    out = []
    buf = ""
    # 按空行分段，尽量不切断完整段落
    for para in re.split(r"\\n\\s*\\n+", text):
        para = para.strip()
        if not para:
            continue
        if len(para) > size:
            if buf:
                out.append(buf); buf = ""
            for i in range(0, len(para), size - overlap):
                out.append(para[i:i + size])
            continue
        cand = para if not buf else buf + "\\n\\n" + para
        if len(cand) <= size:
            buf = cand
        else:
            out.append(buf)
            buf = para[-overlap:] + "\\n\\n" + para if overlap else para
    if buf:
        out.append(buf)
    print("切块完成，共", len(out), "块")
    return out
`

export const MD_TEMPLATE = `# Markdown：按二级标题切块
import re

def split(text, chunk_size, overlap):
    parts = re.split(r'(?m)^(?=## )', text)
    out = [p.strip() for p in parts if p.strip()]
    print("按标题切块，共", len(out), "块")
    return out
`

export const JSON_TEMPLATE = `# JSON：按顶层元素切块
import json

def split(text, chunk_size, overlap):
    try:
        obj = json.loads(text)
    except Exception:
        return [text]
    if isinstance(obj, list):
        out = [json.dumps(x, ensure_ascii=False, indent=2) for x in obj]
    else:
        out = [json.dumps(obj, ensure_ascii=False, indent=2)]
    print("JSON 切块，共", len(out), "块")
    return out
`

export const CSV_TEMPLATE = `# CSV：按行分批，保留表头
def split(text, chunk_size, overlap):
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    header = lines[0]
    out, buf = [], []
    for line in lines[1:]:
        buf.append(line)
        if len(buf) >= chunk_size:
            out.append(header + "\\n" + "\\n".join(buf)); buf = []
    if buf:
        out.append(header + "\\n" + "\\n".join(buf))
    print("CSV 切块，共", len(out), "块")
    return out
`

export const PARSE_TEMPLATES = [
  { id: 'p_text', name: '通用文本解析', builtin: true, code: `# 解析：把文件原始字节解成文本
# 参数: data(bytes) 文件字节, filename(str) 文件名
# 返回: 字符串（全文），或 (全文, page_spans) 保留页码
def parse(data, filename):
    txt = data.decode("utf-8", errors="replace")
    print("解析", filename, len(txt), "字符")
    return txt
` },
  { id: 'p_gbk', name: '中文 GBK 文本解析', builtin: true, code: `# 中文文本：先试 utf-8，再退回 gb18030
def parse(data, filename):
    for enc in ("utf-8-sig", "gb18030", "big5"):
        try:
            txt = data.decode(enc)
            print("编码", enc)
            return txt
        except UnicodeDecodeError:
            continue
    return data.decode("gb18030", errors="replace")
` },
  { id: 'p_json', name: 'JSON 美化输出', builtin: true, code: `# JSON：解析后缩进美化，便于阅读/切块
import json

def parse(data, filename):
    obj = json.loads(data.decode("utf-8", errors="replace"))
    return json.dumps(obj, ensure_ascii=False, indent=2)
` },
  { id: 'p_csv', name: 'CSV 转 Markdown 表格', builtin: true, code: `# CSV：转成 Markdown 表格文本
import csv, io

def parse(data, filename):
    txt = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(txt)))
    if not rows:
        return ""
    head = "| " + " | ".join(rows[0]) + " |"
    sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
    body = ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\\n".join([head, sep] + body)
` },
  { id: 'p_pdf', name: 'PDF 逐页解析（带页码）', builtin: true, code: `# PDF：逐页抽取文本，返回 (全文, page_spans) 保留页码
# FILE_PATH 是沙箱注入的临时文件路径（只读）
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
    print("共", len(parts), "页")
    return "\\n".join(parts), spans
` },
  { id: 'p_docx', name: 'Word 解析（保留标题层级）', builtin: true, code: `# Word：用 python-docx 抽段落，标题转 Markdown # 号
# FILE_PATH 是沙箱注入的临时文件路径（只读）
import docx

def parse(data, filename):
    d = docx.Document(FILE_PATH)
    lines = []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        name = ((p.style.name if p.style else "") or "").lower()
        if name.startswith("heading") or name.startswith("标题"):
            try:
                lvl = int(name.split()[-1])
            except Exception:
                lvl = 1
            lines.append("#" * min(lvl, 6) + " " + t)
        else:
            lines.append(t)
    print("共", len(lines), "段")
    return "\\n".join(lines)
` },
  { id: 'p_xlsx', name: 'Excel 转 Markdown 表格', builtin: true, code: `# Excel：用 openpyxl 把每个工作表转成 Markdown 表格
# FILE_PATH 是沙箱注入的临时文件路径（只读）
import openpyxl

def parse(data, filename):
    wb = openpyxl.load_workbook(FILE_PATH, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
        if not rows:
            continue
        out.append("## " + ws.title)
        head = "| " + " | ".join("" if c is None else str(c) for c in rows[0]) + " |"
        sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
        body = ["| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in rows[1:]]
        out.extend([head, sep] + body)
        out.append("")
    print("共", len(wb.worksheets), "个工作表")
    return "\\n".join(out)
` },
]

export const BUILTIN_PARSE_TYPES = {
  p_text: ['txt'], p_gbk: ['txt'], p_json: ['json'], p_csv: ['csv'],
  p_pdf: ['pdf'], p_docx: ['docx'], p_xlsx: ['xlsx'],
}
