"""审计动作：解析与切块。"""
from __future__ import annotations

DEVTOOLS_ACTIONS: list[dict] = [
    {"code": "chunk_dev_run", "label": "运行切块预览", "desc": "在「解析与切块」里运行自定义切块代码预览", "group": "解析与切块"},
    {"code": "chunk_dev_parse_run", "label": "运行解析预览", "desc": "在「解析与切块」里运行自定义解析代码预览", "group": "解析与切块"},
    {"code": "chunk_method_save", "label": "保存切块方法草稿", "desc": "保存自定义切块方法（未提交，暂不参与入库）", "group": "解析与切块"},
    {"code": "chunk_method_commit", "label": "提交切块方法", "desc": "提交并启用自定义切块方法（可能提示受影响文档）", "group": "解析与切块"},
    {"code": "chunk_method_delete", "label": "删除切块方法", "desc": "删除自定义切块方法", "group": "解析与切块"},
    {"code": "chunk_method_set_default", "label": "设为默认切块方法", "desc": "把某个切块方法设为个人默认", "group": "解析与切块"},
    {"code": "chunk_method_clear_default", "label": "清空默认切块方法", "desc": "恢复使用内置默认切块方法", "group": "解析与切块"},
    {"code": "chunk_method_group_delete", "label": "删除切块方法分组", "desc": "删除切块方法分组（方法回到未分组）", "group": "解析与切块"},
    {"code": "chunk_method_fallback", "label": "切块方法回退", "desc": "自定义切块方法执行失败时回退到内置方法", "group": "解析与切块"},
    {"code": "parse_method_save", "label": "保存解析方法草稿", "desc": "保存自定义解析方法（未提交）", "group": "解析与切块"},
    {"code": "parse_method_commit", "label": "提交解析方法", "desc": "提交并启用自定义解析方法", "group": "解析与切块"},
    {"code": "parse_method_delete", "label": "删除解析方法", "desc": "删除自定义解析方法", "group": "解析与切块"},
    {"code": "parse_method_set_default", "label": "设为默认解析方法", "desc": "把某个解析方法设为个人默认", "group": "解析与切块"},
    {"code": "parse_method_clear_default", "label": "清空默认解析方法", "desc": "恢复使用内置默认解析方法", "group": "解析与切块"},
    {"code": "parse_method_group_delete", "label": "删除解析方法分组", "desc": "删除解析方法分组（方法回到未分组）", "group": "解析与切块"},
]
