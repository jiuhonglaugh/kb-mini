"""审计动作：系统管理。"""
from __future__ import annotations

ADMIN_ACTIONS: list[dict] = [
    {"code": "get_settings", "label": "查看个人设置", "desc": "读取自己的检索与切块参数设置", "group": "系统管理"},
    {"code": "update_settings", "label": "修改个人设置", "desc": "保存自己的检索与切块参数设置", "group": "系统管理"},
    {"code": "profile_create", "label": "创建模型接口", "desc": "新建向量化 / 问答 / 重排模型接口", "group": "系统管理"},
    {"code": "profile_update", "label": "修改模型接口", "desc": "修改模型接口配置", "group": "系统管理"},
    {"code": "profile_delete", "label": "删除模型接口", "desc": "删除模型接口", "group": "系统管理"},
    {"code": "profile_test", "label": "测试模型接口", "desc": "测试模型接口连通性", "group": "系统管理"},
    {"code": "profile_set_default", "label": "设为默认模型接口", "desc": "把某个模型接口设为所属范围的默认", "group": "系统管理"},
    {"code": "list_profiles", "label": "查看模型接口列表", "desc": "列出个人 / 团队的模型接口", "group": "系统管理"},
    {"code": "test_embedding", "label": "测试向量化接口", "desc": "测试 Embedding 服务连通性", "group": "系统管理"},
    {"code": "test_llm", "label": "测试问答模型", "desc": "测试 LLM 问答模型连通性", "group": "系统管理"},
    {"code": "list_users", "label": "查看用户列表", "desc": "管理员查看用户列表", "group": "系统管理"},
    {"code": "admin_create_user", "label": "创建用户", "desc": "管理员创建新用户", "group": "系统管理"},
    {"code": "admin_reset_pwd", "label": "重置用户密码", "desc": "管理员重置指定用户的密码", "group": "系统管理"},
    {"code": "admin_delete_user", "label": "删除用户", "desc": "管理员删除用户（先检查阻塞项）", "group": "系统管理"},
    {"code": "admin_disable_user", "label": "禁用用户", "desc": "管理员禁用用户账号", "group": "系统管理"},
    {"code": "admin_enable_user", "label": "启用用户", "desc": "管理员启用被禁用的账号", "group": "系统管理"},
    {"code": "sandbox_get_config", "label": "查看沙箱限制", "desc": "查看自定义解析 / 切块代码的运行沙箱配置", "group": "系统管理"},
    {"code": "sandbox_save_config", "label": "修改沙箱限制", "desc": "修改沙箱配置（全局生效）", "group": "系统管理"},
    {"code": "mcp_access_update", "label": "修改 MCP 访问白名单", "desc": "修改 MCP 允许的主机与 DNS rebinding 开关（热生效）", "group": "系统管理"},
    {"code": "sys_config_get", "label": "查看系统参数", "desc": "读取系统运行参数（26 项与最近变更）", "group": "系统管理"},
    {"code": "sys_config_update", "label": "修改系统参数", "desc": "修改系统运行参数并热生效（写入历史）", "group": "系统管理"},
    {"code": "sys_config_reset", "label": "恢复系统参数默认", "desc": "删除库内覆盖，回落到 .env 默认值", "group": "系统管理"},
    {"code": "sys_config_rollback", "label": "回滚系统参数", "desc": "把系统参数回滚到某次修改之前", "group": "系统管理"},
    {"code": "sys_config_export", "label": "导出系统生效配置", "desc": "导出生效配置快照（密钥脱敏）", "group": "系统管理"},
]
