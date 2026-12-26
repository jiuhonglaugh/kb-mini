"""自定义解析沙箱全局配置的默认值与目录。"""
from __future__ import annotations

KEY = "sandbox_config"

# 默认放通的包：基础纯计算模块 + 三个文档解析库
DEFAULT_ALLOWED = [
    "re", "math", "json", "csv", "io", "collections", "datetime",
    "string", "itertools", "functools", "statistics", "decimal",
    "pypdf", "docx", "openpyxl",
]
# 默认拦截：写文件、删文件（防手滑），联网与子进程默认也拦（当前沙箱本就不提供）
DEFAULT_BLOCKED = ["file_write", "file_delete", "network", "subprocess"]
# 自定义禁止项：模块名（import 时拦截）/ 函数调用名（调用时拦截）
DEFAULT_BLOCKED_IMPORTS = []
DEFAULT_BLOCKED_CALLS = []

DEFAULT_CONFIG = {
    "allowed_packages": DEFAULT_ALLOWED,
    "blocked_ops": DEFAULT_BLOCKED,
    "blocked_imports": DEFAULT_BLOCKED_IMPORTS,
    "blocked_calls": DEFAULT_BLOCKED_CALLS,
    "timeout_sec": 12,
    "max_output_chars": 200000,
}

# 供设置页展示的可选包目录
PACKAGE_CATALOG = [
    {"name": "re", "label": "re 正则", "note": "纯计算，安全"},
    {"name": "math", "label": "math 数学", "note": "纯计算，安全"},
    {"name": "json", "label": "json", "note": "纯计算，安全"},
    {"name": "csv", "label": "csv 表格", "note": "纯计算，安全"},
    {"name": "io", "label": "io（BytesIO 等）", "note": "含 io.open，可配合拦截规则防写"},
    {"name": "collections", "label": "collections", "note": "纯计算，安全"},
    {"name": "datetime", "label": "datetime", "note": "纯计算，安全"},
    {"name": "string", "label": "string", "note": "纯计算，安全"},
    {"name": "itertools", "label": "itertools", "note": "纯计算，安全"},
    {"name": "functools", "label": "functools", "note": "纯计算，安全"},
    {"name": "statistics", "label": "statistics", "note": "纯计算，安全"},
    {"name": "decimal", "label": "decimal", "note": "纯计算，安全"},
    {"name": "pypdf", "label": "pypdf（PDF 解析）", "note": "文档解析库"},
    {"name": "docx", "label": "python-docx（Word 解析）", "note": "文档解析库"},
    {"name": "openpyxl", "label": "openpyxl（Excel 解析）", "note": "文档解析库"},
]

# 供设置页展示的可拦截操作目录
BLOCKED_OPS_CATALOG = [
    {"id": "file_write", "label": "禁止写文件", "note": "open(w/a/x/+)、Path.write_*"},
    {"id": "file_delete", "label": "禁止删文件", "note": "os.remove/unlink、shutil.rmtree 等"},
    {"id": "network", "label": "禁止联网", "note": "socket、urllib、http.client"},
    {"id": "subprocess", "label": "禁止起子进程", "note": "os.system、subprocess、os.popen"},
]

# 自定义禁止项的常见建议（点击即添加，也可手动输入）
BLOCKED_IMPORT_SUGGESTIONS = ["os", "sys", "pickle", "importlib", "ctypes", "builtins", "pathlib", "glob"]
BLOCKED_CALL_SUGGESTIONS = ["eval", "exec", "compile", "__import__", "globals", "locals", "getattr", "setattr", "open"]
