"""认证相关路由：初始化向导、登录、登出、当前用户、API Token 管理。"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import auth, permissions, token_scope
from ..config import settings
from ..database import get_db
from ..schemas import (
    ChangePasswordIn,
    InitIn,
    LoginIn,
    OkOut,
    TokenCreatedOut,
    TokenCreateIn,
    TokenMcpImagesIn,
    TokenOut,
    TokenPermissionsIn,
    TokenPermissionsOut,
    TokenRewriteIn,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# 登录失败简易限流：单 IP 5 分钟内连续失败 10 次后短暂拒绝，缓解密码爆破。
_login_failures: dict[str, list[float]] = {}
_login_fail_lock = threading.Lock()
LOGIN_FAIL_WINDOW = 300
LOGIN_FAIL_MAX = 10


def _login_throttled(ip: str) -> bool:
    now = time.monotonic()
    with _login_fail_lock:
        hits = [t for t in _login_failures.get(ip, []) if now - t < LOGIN_FAIL_WINDOW]
        _login_failures[ip] = hits
        return len(hits) >= LOGIN_FAIL_MAX


def _record_login_failure(ip: str) -> None:
    now = time.monotonic()
    with _login_fail_lock:
        hits = [t for t in _login_failures.get(ip, []) if now - t < LOGIN_FAIL_WINDOW]
        hits.append(now)
        _login_failures[ip] = hits


def _clear_login_failures(ip: str) -> None:
    with _login_fail_lock:
        _login_failures.pop(ip, None)


@router.get("/status")
def auth_status():
    """前端据此决定显示初始化向导还是登录页。"""
    initialized = auth.count_users() > 0
    return {"initialized": initialized, "allow_register": False}


@router.post("/init", response_model=UserOut)
def init_admin(payload: InitIn, response: Response, request: Request):
    """首次启动时创建管理员账号——仅当系统还没有任何用户时允许。"""
    if auth.count_users() > 0:
        raise HTTPException(status_code=409, detail="系统已初始化，不能重复设置管理员")
    uid = auth.create_user(payload.username, payload.password, is_admin=True)
    # 首个管理员即超级管理员（唯一不可被他人降级/禁用的锚点）
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET is_super_admin=1 WHERE id=? AND "
            "NOT EXISTS (SELECT 1 FROM users u2 WHERE u2.is_super_admin=1)",
            (uid,),
        )
    row = auth.get_user_by_id(uid)
    # 初始化后直接登录
    token = auth.create_jwt(row["id"], row["username"])
    response.set_cookie(
        key=auth.COOKIE_NAME, value=token, httponly=True, samesite="lax",
        secure=auth.cookie_secure(request),
        max_age=settings.jwt_expire_hours * 3600, path="/",
    )
    response.headers["X-Access-Token"] = token
    auth.audit(row["id"], "web", "init_admin", ip="")
    return _user_out(row)


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, response: Response, request: Request):
    ip = auth.client_ip(request)
    if _login_throttled(ip):
        auth.audit(None, "web", "login",
                   f"username={str(payload.username or '')[:40]} 登录失败超限", ip=ip, status="denied")
        raise HTTPException(status_code=429, detail="登录尝试过于频繁，请稍后再试")
    row = auth.get_user_by_name(payload.username)
    if row is None or not auth.verify_password(payload.password, row["password_hash"]):
        _record_login_failure(ip)
        # 登录失败也记审计（status=denied，action=login），供概览「安全与访问」统计登录失败次数与来源 IP
        auth.audit(row["id"] if row is not None else None, "web", "login",
                   f"username={str(payload.username or '')[:40]} 登录失败", ip=ip, status="denied")
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if row["disabled"]:
        auth.audit(row["id"], "web", "login",
                   f"username={str(payload.username or '')[:40]} 账号已禁用", ip=ip, status="denied")
        raise HTTPException(status_code=403, detail="该账号已被禁用，请联系管理员")
    with get_db() as conn:
        conn.execute("UPDATE users SET last_login_at=datetime('now') WHERE id=?", (row["id"],))
    token = auth.create_jwt(row["id"], row["username"])
    _clear_login_failures(ip)
    response.set_cookie(
        key=auth.COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=auth.cookie_secure(request),
        max_age=settings.jwt_expire_hours * 3600,
        path="/",
    )
    # 同时把 token 放响应头，方便前端存内存用 Bearer 调接口
    response.headers["X-Access-Token"] = token
    auth.audit(row["id"], "web", "login", ip=ip)
    return _user_out(row)


@router.post("/logout", response_model=OkOut)
def logout(response: Response, request: Request, user=Depends(auth.current_user)):
    response.delete_cookie(auth.COOKIE_NAME, path="/", secure=auth.cookie_secure(request))
    return OkOut()


@router.get("/me", response_model=UserOut)
def me(user=Depends(auth.current_user)):
    return _user_out(user)


@router.put("/password", response_model=OkOut)
def change_password(payload: ChangePasswordIn, user=Depends(auth.current_user)):
    """当前用户修改自己的密码：校验旧密码后更新为新密码。"""
    # 用 API Token 调 REST 时可能拿不到 password_hash，重新按 id 取完整行
    row = auth.get_user_by_id(user["id"])
    if row is None or not auth.verify_password(payload.old_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="旧密码不正确")
    if payload.new_password == payload.old_password:
        raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")
    hashed = auth.hash_password(payload.new_password)
    with get_db() as conn:
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hashed, user["id"]))
    auth.audit(user["id"], "web", "change_password")
    return OkOut(message="密码已修改")


# ---------- API Token ----------
@router.get("/tokens", response_model=list[TokenOut])
def list_tokens(user=Depends(auth.current_user)):
    auth.audit(user["id"], "web", "list_tokens")
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, name, prefix, created_at, last_used_at, revoked, query_rewrite, mcp_images
               FROM api_tokens WHERE user_id=? ORDER BY id DESC""",
            (user["id"],),
        ).fetchall()
    result = []
    for r in rows:
        summary = token_scope.token_summary(user["id"], r["id"])
        result.append(
            TokenOut(
                id=r["id"],
                name=r["name"],
                prefix=r["prefix"],
                created_at=r["created_at"],
                last_used_at=r["last_used_at"],
                revoked=bool(r["revoked"]),
                doc_count=summary["doc_count"],
                kb_count=summary["kb_count"],
                team_count=summary.get("team_count", 0),
                stale_count=summary.get("stale_count", 0),
                query_rewrite=token_scope.normalize_rewrite_mode(r["query_rewrite"]),
                mcp_images=bool(r["mcp_images"]),
            )
        )
    return result


@router.post("/tokens", response_model=TokenCreatedOut)
def create_token(payload: TokenCreateIn, user=Depends(auth.current_user)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Token 名称不能为空")
    # 同一用户下名称唯一（strip 后比较，兼容首尾空格）
    with get_db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM api_tokens WHERE user_id=? AND TRIM(name)=? LIMIT 1",
            (user["id"], name),
        ).fetchone()
    if dup:
        raise HTTPException(status_code=409, detail=f"已存在名为「{name}」的 Token，请换一个名称")
    token, prefix = auth.create_api_token(user["id"], name)
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM api_tokens WHERE user_id=? AND prefix=? ORDER BY id DESC LIMIT 1",
            (user["id"], prefix),
        ).fetchone()
    token_id = row["id"] if row else 0
    # 写入文档授权（空 = 无权，符合"旧/新 token 默认严格无权"的安全语义）
    token_scope.set_permissions(user["id"], token_id, payload.doc_ids)
    if token_id and not payload.mcp_images:
        token_scope.set_mcp_images(user["id"], token_id, False)
    auth.audit(user["id"], "web", "create_token", name)
    summary = token_scope.token_summary(user["id"], token_id) if token_id else {"doc_count": 0, "kb_count": 0}
    return TokenCreatedOut(
        id=token_id,
        name=name,
        prefix=prefix,
        created_at="",
        last_used_at=None,
        revoked=False,
        doc_count=summary["doc_count"],
        kb_count=summary["kb_count"],
        team_count=summary.get("team_count", 0),
        stale_count=summary.get("stale_count", 0),
        mcp_images=bool(payload.mcp_images),
        token=token,
    )


@router.get("/tokens/{token_id}/permissions", response_model=TokenPermissionsOut)
def get_token_permissions(token_id: int, user=Depends(auth.current_user)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM api_tokens WHERE id=? AND user_id=?", (token_id, user["id"])
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Token 不存在")
    auth.audit(user["id"], "web", "get_token_permissions", f"token={token_id}")
    return TokenPermissionsOut(**token_scope.permissions_out(user["id"], token_id))


@router.put("/tokens/{token_id}/permissions", response_model=TokenPermissionsOut)
def update_token_permissions(
    token_id: int, payload: TokenPermissionsIn, user=Depends(auth.current_user)
):
    token_scope.set_permissions(user["id"], token_id, payload.doc_ids)
    auth.audit(user["id"], "web", "update_token_permissions", f"token={token_id} docs={len(payload.doc_ids)}")
    return TokenPermissionsOut(**token_scope.permissions_out(user["id"], token_id))


@router.put("/tokens/{token_id}/rewrite", response_model=OkOut)
def update_token_rewrite(token_id: int, payload: TokenRewriteIn, user=Depends(auth.current_user)):
    """更新 Token 的服务端问题改写档位：off / fallback / always。"""
    raw = str(payload.mode or "").strip().lower()
    if raw not in token_scope.REWRITE_MODES:
        raise HTTPException(status_code=400, detail="问题改写档位只能是 off / fallback / always")
    token_scope.set_rewrite(user["id"], token_id, raw)
    auth.audit(user["id"], "web", "update_token_rewrite", f"token={token_id} rw={raw}")
    return OkOut(message=f"问题改写已设为：{token_scope.REWRITE_MODE_LABELS[raw]}")


@router.put("/tokens/{token_id}/mcp-images", response_model=OkOut)
def update_token_mcp_images(
    token_id: int, payload: TokenMcpImagesIn, user=Depends(auth.current_user)
):
    """更新 Token 的「MCP 返回原图」开关：开启时 retrieve 命中图片块会附原图 image content。"""
    token_scope.set_mcp_images(user["id"], token_id, payload.enabled)
    auth.audit(user["id"], "web", "update_token_mcp_images",
               f"token={token_id} enabled={int(bool(payload.enabled))}")
    return OkOut(message="已开启：MCP 检索命中图片块时附原图" if payload.enabled
                         else "已关闭：MCP 检索只返回 OCR 文字，不附原图")


@router.get("/tokens/doc-tree")
def token_doc_tree(user=Depends(auth.current_user)):
    """当前用户的 团队→知识库→文档 三层树，供 token 权限勾选。"""
    auth.audit(user["id"], "web", "token_doc_tree")
    return token_scope.doc_tree(user["id"])


@router.post("/tokens/{token_id}/toggle", response_model=OkOut)
def toggle_token(token_id: int, user=Depends(auth.current_user)):
    """启用 / 吊销 来回切换。"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT revoked FROM api_tokens WHERE id=? AND user_id=?",
            (token_id, user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Token 不存在")
        new_revoked = 0 if row["revoked"] else 1
        conn.execute(
            "UPDATE api_tokens SET revoked=? WHERE id=? AND user_id=?",
            (new_revoked, token_id, user["id"]),
        )
    auth.audit(user["id"], "web", "toggle_token", f"token={token_id} revoked={new_revoked}")
    return OkOut(message="已启用" if new_revoked == 0 else "已吊销")


@router.delete("/tokens/{token_id}", response_model=OkOut)
def delete_token(token_id: int, user=Depends(auth.current_user)):
    """物理删除 Token（权限记录由外键级联清理）。"""
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM api_tokens WHERE id=? AND user_id=?",
            (token_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Token 不存在")
    auth.audit(user["id"], "web", "delete_token", str(token_id))
    return OkOut(message="已删除")


def _user_out(row) -> UserOut:
    created_by = int(row["created_by"]) if "created_by" in row.keys() else 0
    cname = "系统"
    if created_by:
        creator = auth.get_user_by_id(created_by)
        cname = creator["username"] if creator is not None else f"#{created_by}"
    return UserOut(
        id=row["id"],
        username=row["username"],
        is_admin=bool(row["is_admin"]),
        created_at=row["created_at"],
        disabled=bool(row["disabled"]) if "disabled" in row.keys() else False,
        last_login_at=row["last_login_at"] if "last_login_at" in row.keys() else None,
        is_super_admin=bool(row["is_super_admin"]) if "is_super_admin" in row.keys() else False,
        created_by=created_by,
        created_by_name=cname,
        capabilities=permissions.global_capabilities(dict(row)),
        is_readonly=permissions.is_readonly_user(dict(row)),
    )
