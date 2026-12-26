"""权限总览矩阵（GET /api/me/permission-matrix）与当前用户角色快照。"""
from __future__ import annotations

from ..database import get_db
from .common import is_admin
from .users import global_capabilities, is_readonly_user


# ==================== 权限总览矩阵（GET /api/me/permission-matrix） ====================
# 与上面的判定规则同文件维护：常量变了这里要跟着核对。
# 单元格取值：yes=可以；no=不可以；owner=仅该资源创建者本人；cond=需满足前置条件（见 note）
MATRIX_COLUMNS = [
    {"key": "admin", "label": "系统管理员"},
    {"key": "team_owner", "label": "团队所有者"},
    {"key": "team_admin", "label": "团队管理员"},
    {"key": "team_editor", "label": "编辑 / 贡献者"},
    {"key": "team_viewer", "label": "只读成员"},
    {"key": "guest", "label": "访客 / 非成员"},
]

_Y, _N, _O, _C = "yes", "no", "owner", "cond"


def _row(group, action, note, admin, team_owner, team_admin, team_editor, team_viewer, guest):
    return {
        "group": group, "action": action, "note": note,
        "values": {"admin": admin, "team_owner": team_owner, "team_admin": team_admin,
                   "team_editor": team_editor, "team_viewer": team_viewer, "guest": guest},
    }


MATRIX_ROWS = [
    _row("系统", "管理全部账号与团队、任命 / 变更团队所有者", "", _Y, _N, _N, _N, _N, _N),
    _row("系统", "授予 / 撤销系统能力（team.create / user.manage / audit.view）", "", _Y, _N, _N, _N, _N, _N),
    _row("系统", "全局配置：解析沙箱、MCP 访问白名单、数据清理", "scope=global，对所有用户生效", _Y, _N, _N, _N, _N, _N),
    _row("系统", "查看审计日志", "非管理员默认只看本人及自己创建的子用户记录，范围由 audit.view 能力决定", _Y, _C, _C, _C, _C, _C),
    _row("团队", "维护团队成员、角色、邀请码", "", _Y, _Y, _Y, _N, _N, _N),
    _row("团队", "解散团队", "", _Y, _N, _N, _N, _N, _N),
    _row("团队", "创建团队知识库", "owner / admin 需该团队开启「允许创建知识库」", _Y, _C, _C, _N, _N, _N),
    _row("团队库", "查看 / 检索团队库", "有效档位 = 库默认档位与角色保底档位的较大者，且不超过角色上限；ACL 可在上限内收紧或放开", _Y, _Y, _Y, _Y, _Y, _N),
    _row("团队库", "上传 / 重建索引 / 编辑 / 删除文档", "需 edit 及以上档位", _Y, _Y, _Y, _Y, _N, _N),
    _row("团队库", "下载文档原文件", "库可关闭下载；默认 edit 及以上可下载，viewer 需库级 ACL 显式放开", _Y, _C, _C, _C, _N, _N),
    _row("团队库", "管理库授权（库级 / 文档级 ACL）", "库创建者或系统管理员", _Y, _O, _O, _O, _N, _N),
    _row("团队库", "删除知识库", "需 manage 档：库创建者或管理员；团队库可经 ACL 授 manage（不超过角色上限）", _Y, _O, _N, _N, _N, _N),
    _row("个人库", "访问个人知识库", "个人库只对创建者本人可见；系统管理员也不能直接读取，需转入团队库后才能接管", _O, _O, _O, _O, _O, _O),
    _row("开发", "解析与切块（自定义切块 / 解析方法开发、提交）", "只读用户（没有任何自己的库、可写团队角色或 team.create 能力）不可用", _Y, _Y, _Y, _Y, _C, _C),
]

MATRIX_NOTES = [
    "团队库有效档位 = min( max(库默认档位, 角色保底档位), 角色上限 )；库级 / 文档级 ACL 只能在角色上限内调整。",
    "角色上限：owner / admin = manage（授权），editor / contributor = edit，viewer = read，guest = none。",
    "角色保底：owner / admin / editor / contributor 至少可编辑；viewer 只读；库默认 explicitly none 时不抬高。",
    "权限判定统一由后端 permissions 模块（app/permissions/）收口，网页 / REST API / MCP 三条链路共用同一套规则。",
]


def permission_matrix(user: dict) -> dict:
    """返回权限总览矩阵 + 当前用户的角色快照（任意登录用户可读）。"""
    uid = int(user["id"])
    teams = []
    with get_db() as conn:
        rows = conn.execute(
            """SELECT t.id, t.name, m.role FROM team_members m JOIN teams t ON t.id = m.team_id
               WHERE m.user_id=? ORDER BY t.id""", (uid,),
        ).fetchall()
        for r in rows:
            teams.append({"team_id": int(r["id"]), "name": r["name"], "role": r["role"]})
    return {
        "columns": MATRIX_COLUMNS,
        "rows": MATRIX_ROWS,
        "notes": MATRIX_NOTES,
        "me": {
            "user_id": uid,
            "is_admin": is_admin(user),
            "is_readonly": is_readonly_user(user),
            "capabilities": global_capabilities(user),
            "teams": teams,
        },
    }
