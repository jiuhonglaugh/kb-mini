"""轻量 Markdown -> HTML 块级渲染（零依赖、先转义防 XSS）。"""
from __future__ import annotations

import html
import re

from .inline import _inline


def render_markdown(md: str) -> str:
    md = md.replace("\r\n", "\n").replace("\r", "\n")
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)

    def is_table_sep(line: str) -> bool:
        return bool(re.match(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", line))

    while i < n:
        line = lines[i]

        # 代码块 ```
        if line.strip().startswith("```"):
            lang = line.strip()[3:].strip()
            i += 1
            buf: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            i += 1  # 跳过结束 ```
            cls = f' class="lang-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{chr(10).join(buf)}</code></pre>")
            continue

        # 标题 #
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            level = len(m.group(1))
            out.append(f"<h{level}>{_inline(html.escape(m.group(2)))}</h{level}>")
            i += 1
            continue

        # 水平线
        if re.match(r"^\s*(---+|\*\*\*+|___+)\s*$", line):
            out.append("<hr>")
            i += 1
            continue

        # 表格
        if "|" in line and i + 1 < n and is_table_sep(lines[i + 1]):
            header_cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append("<table><thead><tr>")
            for c in header_cells:
                out.append(f"<th>{_inline(html.escape(c))}</th>")
            out.append("</tr></thead><tbody>")
            i += 2
            while i < n and "|" in lines[i] and lines[i].strip():
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>")
                for c in cells:
                    out.append(f"<td>{_inline(html.escape(c))}</td>")
                out.append("</tr>")
                i += 1
            out.append("</tbody></table>")
            continue

        # 引用 >
        if line.strip().startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(html.escape(lines[i].strip().lstrip(">").strip()))
                i += 1
            out.append(f"<blockquote>{_inline('<br>'.join(buf))}</blockquote>")
            continue

        # 列表 - / * / 1.
        if re.match(r"^\s*([-*+]|\d+\.)\s+", line):
            ordered = bool(re.match(r"^\s*\d+\.\s+", line))
            tag = "ol" if ordered else "ul"
            items: list[str] = []
            while i < n:
                m2 = re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$", lines[i])
                if not m2:
                    break
                items.append(f"<li>{_inline(html.escape(m2.group(1)))}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue

        # 空行
        if not line.strip():
            out.append("")
            i += 1
            continue

        # 普通段落：合并连续非空行
        para = [html.escape(line)]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,6})\s|^\s*```|^\s*>|^\s*[-*+]\s|^\s*\d+\.\s|^\s*(---+|\*\*\*+|___+)\s*$", lines[i]):
            para.append(html.escape(lines[i].strip()))
            i += 1
        out.append(f"<p>{_inline('<br>'.join(para))}</p>")

    html_out = "\n".join(out)
    # 去掉多余空行
    html_out = re.sub(r"\n{3,}", "\n\n", html_out)
    return html_out.strip()
