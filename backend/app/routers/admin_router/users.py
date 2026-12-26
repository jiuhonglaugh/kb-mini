"""用户管理（仅管理员 / 获授 user.manage 的委派管理者）。"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, permissions, settings_store
from ...database import get_db
from ...schemas import OkOut, UserCreateIn, UserOut, UserPasswordIn, UserUpdateIn
from .common import _assert_can_touch, _user_mgr, _user_out

router = APIRouter()


@router.get("/users", response_model=list[UserOut])
def list_users(admin=Depends(_user_mgr)):
    auth.audit(admin["id"], "web", "list_users")
    with get_db() as conn:
        base = """SELECT u.*, c.username AS created_by_name
                  FROM users u LEFT JOIN users c ON c.id=u.created_by"""
        if permissions.is_admin(admin):
            rows = conn.execute(f"{base} ORDER BY u.id").fetchall()
        else:
            ids = permissions.managed_user_ids(admin)
            marks = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"{base} WHERE u.id IN ({marks}) ORDER BY u.id", ids
            ).fetchall()
    return [_user_out(dict(r)) for r in rows]


@router.post("/users", response_model=UserOut)
def create_user(payload: UserCreateIn, admin=Depends(_user_mgr)):
    if auth.get_user_by_name(payload.username) is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")
    real_admin = permissions.is_admin(admin)
    if payload.is_admin and not real_admin:
        raise HTTPException(status_code=403, detail="仅系统管理员可创建管理员账号")
    # 只有系统管理员能给用户配置权限；非管理员只能创建仅具基础功能的普通用户
    if payload.capabilities and not real_admin:
        auth.audit(admin["id"], "web", "access_denied",
                   "capability=config_permissions", status="denied",
                   resource_type="capability")
        raise HTTPException(status_code=403, detail="仅系统管理员可给用户配置权限")
    caps_spec = []
    for it in payload.capabilities:
        cap = it.get("capability") if isinstance(it, dict) else None
        if cap not in permissions.CAPABILITIES:
            raise HTTPException(status_code=400, detail=f"未知能力：{cap}")
        stype = (it.get("scope_type") or "global") if isinstance(it, dict) else "global"
        sid = int(it.get("scope_id") or 0) if isinstance(it, dict) else 0
        if stype not in ("global", "team"):
            raise HTTPException(status_code=400, detail="scope_type 无效")
        caps_spec.append((cap, stype, sid))
    # created_by 记录创建者：非管理员只能看到/管理自己创建的子用户及其后代
    uid = auth.create_user(payload.username, payload.password, is_admin=payload.is_admin,
                           created_by=admin["id"])
    if caps_spec:
        with get_db() as conn:
            conn.executemany(
                """INSERT INTO user_capabilities(user_id, capability, scope_type, scope_id, granted_by)
                   VALUES(?,?,?,?,?)""",
                [(uid, cap, stype, sid, admin["id"]) for cap, stype, sid in caps_spec],
            )
        auth.audit(admin["id"], "web", "acl_change",
                   f"capabilities user={uid} n={len(caps_spec)}",
                   resource_type="capability", resource_id=uid)
    auth.audit(admin["id"], "web", "admin_create_user", payload.username)
    return _user_out(auth.get_user_by_id(uid), created_by_name=admin["username"])


@router.delete("/users/{user_id}", response_model=OkOut)
def delete_user(user_id: int, admin=Depends(_user_mgr)):
    """删除用户。

    删之前先把「删不动的原因」查清楚并给出可照做的提示（不再让外键冲突变成 500）：
      1. 仍是团队创建者 / 团队知识库授权人 → 409，点名列出团队与库，要求先转交或解散；
      2. 已转交的团队库：把创建者（user_id）与文档/切块归属改成现授权人，避免级联误删团队库；
      3. 该用户给别人授过的权限、生成的邀请码、库归属流转记录 → 改记到执行删除的账号，保留数据与审计链；
      4. 个人知识库随用户级联删除（含文档、切块），随后清理磁盘上的上传目录与个人模型接口。
    """
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能删除当前登录账号")
    _assert_can_touch(admin, user_id)
    upload_dirs: list[Path] = []
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        if row["is_admin"] and not permissions.is_admin(admin):
            raise HTTPException(status_code=403, detail="不能处理管理员账号")
        if row["is_super_admin"] and not admin["is_super_admin"]:
            raise HTTPException(status_code=403, detail="仅超级管理员可处理超级管理员账号")
        uname = row["username"]

        # ---- 1) 阻塞项：团队归属 / 团队库授权还没交出去 ----
        teams = [r["name"] for r in conn.execute(
            "SELECT name FROM teams WHERE creator_id=? ORDER BY id", (user_id,)
        ).fetchall()]
        owned_kbs = [r["name"] for r in conn.execute(
            "SELECT name FROM knowledge_bases WHERE team_id IS NOT NULL AND owner_id=? ORDER BY id",
            (user_id,),
        ).fetchall()]
        blockers: list[str] = []
        if teams:
            shown = "、".join(teams[:5]) + ("…" if len(teams) > 5 else "")
            blockers.append(f"仍是 {len(teams)} 个团队的创建者（{shown}）")
        if owned_kbs:
            shown = "、".join(owned_kbs[:5]) + ("…" if len(owned_kbs) > 5 else "")
            blockers.append(f"仍是 {len(owned_kbs)} 个团队知识库的授权人（{shown}）")
        if blockers:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"无法删除用户「{uname}」：" + "；".join(blockers) +
                    "。请先在「团队与权限」中把这些团队解散（团队下需先清空知识库）、"
                    "或把知识库授权转交给其他成员（系统管理员可直接接管），再回来删除用户。"
                ),
            )

        # ---- 2) 个人模型接口仍被某个团队库引用：先让管理员改绑，别把 RESTRICT 变成 500 ----
        ref_kbs = [r["name"] for r in conn.execute(
            """SELECT DISTINCT k.name FROM knowledge_bases k
               WHERE k.embed_profile_id IN (
                   SELECT id FROM embedding_profiles WHERE scope='user' AND user_id=?)""",
            (user_id,),
        ).fetchall()]
        if ref_kbs:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"无法删除用户「{uname}」：其个人向量化接口仍被 "
                    f"{len(ref_kbs)} 个知识库绑定（{'、'.join(ref_kbs[:5])}）。"
                    "请先在「团队与权限 → 团队模型接口」把这些团队库改绑到团队接口后再删除。"
                ),
            )

        # ---- 3) 已转交的团队库：创建者/文档/切块归属交给现授权人（避免级联误删团队库）----
        conn.execute(
            """UPDATE knowledge_bases SET user_id=owner_id
               WHERE team_id IS NOT NULL AND user_id=? AND owner_id IS NOT NULL AND owner_id<>?""",
            (user_id, user_id),
        )
        conn.execute(
            """UPDATE documents SET user_id=(SELECT k.user_id FROM knowledge_bases k WHERE k.id=documents.kb_id)
               WHERE user_id=? AND kb_id IN (SELECT id FROM knowledge_bases WHERE team_id IS NOT NULL)""",
            (user_id,),
        )
        conn.execute(
            """UPDATE chunks SET user_id=(SELECT k.user_id FROM knowledge_bases k WHERE k.id=chunks.kb_id)
               WHERE user_id=? AND kb_id IN (SELECT id FROM knowledge_bases WHERE team_id IS NOT NULL)""",
            (user_id,),
        )

        # ---- 4) 该用户授出的权限 / 生成的邀请码 / 归属流转记录：改记到操作者，保留数据与审计链 ----
        conn.execute("UPDATE kb_acl SET granted_by=? WHERE granted_by=?", (admin["id"], user_id))
        conn.execute("UPDATE doc_acl SET granted_by=? WHERE granted_by=?", (admin["id"], user_id))
        conn.execute("UPDATE user_capabilities SET granted_by=? WHERE granted_by=?", (admin["id"], user_id))
        conn.execute("UPDATE team_invites SET created_by=? WHERE created_by=?", (admin["id"], user_id))
        for col in ("from_user", "to_user", "operator"):
            conn.execute(f"UPDATE kb_ownership_logs SET {col}=? WHERE {col}=?", (admin["id"], user_id))

        # 记录要清理的上传目录（个人知识库的文档文件），删完数据库后一并删除
        for r in conn.execute(
            """SELECT d.file_path FROM documents d JOIN knowledge_bases k ON k.id=d.kb_id
               WHERE k.team_id IS NULL AND k.user_id=? AND d.file_path IS NOT NULL""",
            (user_id,),
        ).fetchall():
            upload_dirs.append(Path(r["file_path"]).parent)

        # ---- 5) 删除用户本体：个人库/文档/切块/Token/团队关系随外键级联 ----
        try:
            conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        except sqlite3.IntegrityError as e:
            raise HTTPException(
                status_code=409,
                detail=f"无法删除用户「{uname}」：仍被其他记录引用（{str(e)[:120]}）。请先把相关团队 / 授权转交后再删除。",
            )
        # 清理该用户配置（接口表已不挂外键，个人作用域的接口需显式清理；团队共享接口保留）
        conn.execute("DELETE FROM embedding_profiles WHERE scope='user' AND user_id=?", (user_id,))
        conn.execute("DELETE FROM qa_profiles WHERE scope='user' AND user_id=?", (user_id,))
        conn.execute("DELETE FROM app_meta WHERE key=?", (settings_store._user_key(user_id),))

    # 磁盘文件清理放事务之外，失败不影响删除结果
    for d in upload_dirs:
        try:
            shutil.rmtree(d, ignore_errors=True)
        except Exception:  # noqa: BLE001
            pass

    auth.audit(admin["id"], "web", "admin_delete_user", f"user={user_id} name={uname}")
    return OkOut(message="用户已删除")


@router.put("/users/{user_id}/disabled", response_model=OkOut)
def set_user_disabled(user_id: int, payload: UserUpdateIn, admin=Depends(_user_mgr)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能禁用当前登录账号")
    _assert_can_touch(admin, user_id)
    with get_db() as conn:
        row = conn.execute("SELECT id, is_admin, is_super_admin FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        if row["is_admin"] and not permissions.is_admin(admin):
            raise HTTPException(status_code=403, detail="不能处理管理员账号")
        if row["is_super_admin"] and not admin["is_super_admin"]:
            raise HTTPException(status_code=403, detail="仅超级管理员可处理超级管理员账号")
        conn.execute(
            "UPDATE users SET disabled=? WHERE id=?",
            (1 if payload.disabled else 0, user_id),
        )
    action = "admin_disable_user" if payload.disabled else "admin_enable_user"
    auth.audit(admin["id"], "web", action, str(user_id))
    return OkOut(message="已禁用" if payload.disabled else "已启用")


@router.put("/users/{user_id}/password", response_model=OkOut)
def reset_password(user_id: int, payload: UserPasswordIn, admin=Depends(_user_mgr)):
    target = auth.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not permissions.is_admin(admin) and int(user_id) != int(admin["id"]):
        _assert_can_touch(admin, user_id)
    if target["is_admin"] and not permissions.is_admin(admin):
        raise HTTPException(status_code=403, detail="不能处理管理员账号")
    if target["is_super_admin"] and not admin["is_super_admin"]:
        raise HTTPException(status_code=403, detail="仅超级管理员可处理超级管理员账号")
    hashed = auth.hash_password(payload.password)
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash=? WHERE id=?", (hashed, user_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="用户不存在")
    auth.audit(admin["id"], "web", "admin_reset_pwd", str(user_id))
    return OkOut(message="密码已重置")
