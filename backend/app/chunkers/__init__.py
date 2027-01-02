"""可插拔切块器注册表（原 chunkers.py 按职责拆包）。

设计目标：
- 按文档格式自动选择切块策略（.md 走章节切块，doc/pdf 走段落，txt 走通用字符）。
- 内置多种切块器，可在系统设置中切换（chunker="auto" 表示按格式自动）。
- 自定义插件两种扩展方式：
  1) 设置页里新增"分隔符/正则"规则插件（存到该用户配置，安全无代码执行）。
  2) 开发者在 chunker_plugins/ 目录放一个 .py 文件，导出 CHUNKER 字典（含 split 函数），
     服务启动/调用时自动发现，适合任意复杂逻辑。

- `builtins_split.py`：内置切块算法与内置注册表
- `registry.py`：内置 / 文件插件 / 自定义规则插件汇总与按格式推断
- `locate.py`：块 → 源文本字符区间 / 页码映射
- `split_api.py`：统一入口 split / split_detailed / split_detailed_custom
- `sandbox.py`：受限执行用户自定义切块 / 解析代码
- `parse_sandbox.py`：解析代码静态扫描 + 子进程隔离超时运行
"""
from __future__ import annotations

from .builtins_split import (
    BUILTINS,
    FORMAT_DEFAULT,
    split_markdown,
    split_paragraph,
    split_text,
)
from .registry import (
    PLUGIN_DIR,
    _all,
    _custom_plugins,
    _file_plugins,
    _generic_split,
    _resolve_chunker,
    infer_chunker_id,
    list_chunkers,
)
from .locate import (
    _detailed_blocks, _locate_blocks, _page_of, _remap_page_spans,
    find_text_span, resolve_locate_span, span_matches_content,
)
from .sandbox import _SAFE_BUILTINS, _SAFE_MODULES, run_custom_parse, run_custom_split
from .parse_sandbox import _parse_worker, run_custom_parse_safe, scan_parse_code
from .split_api import split, split_detailed, split_detailed_custom

__all__ = [
    "PLUGIN_DIR",
    "BUILTINS",
    "FORMAT_DEFAULT",
    "split_text",
    "split_paragraph",
    "split_markdown",
    "list_chunkers",
    "infer_chunker_id",
    "split",
    "split_detailed",
    "split_detailed_custom",
    "find_text_span",
    "resolve_locate_span",
    "span_matches_content",
    "run_custom_split",
    "run_custom_parse",
    "scan_parse_code",
    "run_custom_parse_safe",
]
