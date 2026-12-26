"""按字符粗略切块，优先在自然断点处断开并带重叠。"""
from __future__ import annotations


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """按字符粗略切块，优先在换行/句号处断开；带重叠，避免语义被切断。"""
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    chunk_size = max(50, chunk_size)
    overlap = max(0, min(overlap, chunk_size // 2))

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            # 在窗口后 1/3 段内找一个自然断点
            window = text[start:end]
            cut = -1
            for sep in ("\n\n", "\n", "。", ". ", "；", ";"):
                pos = window.rfind(sep, len(window) // 2)
                if pos != -1:
                    cut = pos + len(sep)
                    break
            if cut > 0:
                end = start + cut
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = end - overlap if overlap else end
    return chunks
