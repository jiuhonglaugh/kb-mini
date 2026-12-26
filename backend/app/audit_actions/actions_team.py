"""审计动作：团队与权限。"""
from __future__ import annotations

TEAM_ACTIONS: list[dict] = [
    {"code": "team_create", "label": "创建团队", "desc": "新建团队并成为 owner", "group": "团队与权限"},
    {"code": "team_update", "label": "修改团队", "desc": "修改团队名称、描述、默认档位等设置", "group": "团队与权限"},
    {"code": "team_delete", "label": "删除团队", "desc": "解散团队", "group": "团队与权限"},
    {"code": "team_member_add", "label": "添加团队成员", "desc": "向团队添加成员并指定角色", "group": "团队与权限"},
    {"code": "team_member_update", "label": "修改成员角色", "desc": "调整团队成员的角色", "group": "团队与权限"},
    {"code": "team_member_remove", "label": "移除团队成员", "desc": "把成员移出团队", "group": "团队与权限"},
    {"code": "team_invite_create", "label": "生成邀请码", "desc": "创建团队邀请码（默认 viewer）", "group": "团队与权限"},
    {"code": "team_invite_delete", "label": "删除邀请码", "desc": "删除团队邀请码", "group": "团队与权限"},
    {"code": "team_invite_revoke", "label": "撤销邀请码", "desc": "撤销尚未使用的邀请码", "group": "团队与权限"},
    {"code": "team_invite_purge", "label": "清理失效邀请码", "desc": "一键清理已失效的邀请码", "group": "团队与权限"},
    {"code": "team_invite_join", "label": "邀请码加入团队", "desc": "使用邀请码加入团队", "group": "团队与权限"},
    {"code": "acl_change", "label": "修改库/文档授权", "desc": "调整库级默认档位、成员库授权或文档级 ACL", "group": "团队与权限"},
    {"code": "kb_import_team", "label": "导入团队知识库", "desc": "把知识库导入团队空间", "group": "团队与权限"},
    {"code": "kb_ownership_transfer", "label": "移交知识库所有权", "desc": "把知识库授权人移交其他成员", "group": "团队与权限"},
    {"code": "access_denied", "label": "越权/被拒绝", "desc": "权限不足的访问尝试（结果记为 denied）", "group": "团队与权限"},
]
