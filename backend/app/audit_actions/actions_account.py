"""审计动作：账号与登录。"""
from __future__ import annotations

ACCOUNT_ACTIONS: list[dict] = [
    {"code": "login", "label": "登录", "desc": "账号密码登录（成功或失败）", "group": "账号与登录"},
    {"code": "change_password", "label": "修改密码", "desc": "用户修改自己的登录密码", "group": "账号与登录"},
    {"code": "init_admin", "label": "初始化管理员", "desc": "首次启动创建默认管理员账号", "group": "账号与登录"},
    {"code": "create_token", "label": "创建 API Token", "desc": "创建 MCP / REST 访问令牌（明文仅返回一次）", "group": "账号与登录"},
    {"code": "delete_token", "label": "删除 API Token", "desc": "删除访问令牌", "group": "账号与登录"},
    {"code": "toggle_token", "label": "启用/停用 Token", "desc": "启用或停用 API Token", "group": "账号与登录"},
    {"code": "list_tokens", "label": "查看 Token 列表", "desc": "查看自己的 API Token 列表", "group": "账号与登录"},
    {"code": "get_token_permissions", "label": "查看 Token 授权", "desc": "查看令牌的文档可见范围", "group": "账号与登录"},
    {"code": "update_token_permissions", "label": "修改 Token 授权", "desc": "调整令牌的文档可见范围", "group": "账号与登录"},
    {"code": "token_doc_tree", "label": "Token 授权树", "desc": "查看令牌授权用的知识库 / 文档树", "group": "账号与登录"},
    {"code": "update_token_rewrite", "label": "修改 Token 问题改写", "desc": "调整令牌的服务端问题改写档位（关闭 / 低分兜底 / 总是改写）", "group": "账号与登录"},
    {"code": "update_token_mcp_images", "label": "修改 Token 返回原图", "desc": "调整令牌的「MCP 返回原图」开关（retrieve 命中图片块时是否附原图 image content）", "group": "账号与登录"},
    {"code": "token_rest_denied", "label": "拒绝 Token 调 REST", "desc": "API Token 调用 REST 接口被拒（默认仅允许 MCP）", "group": "账号与登录"},
]
