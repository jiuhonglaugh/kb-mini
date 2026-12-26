"""用户查询与管理辅助。"""
from __future__ import annotations

from fastapi import HTTPException

from ..database import get_db
from .common import UserRow
from .credentials import hash_password


def get_user_by_id(user_id: int):
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()


def get_user_by_name(username: str):
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()


def count_users() -> int:
    with get_db() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]


def create_user(username: str, password: str, is_admin: bool = False, created_by: int = 0) -> int:
    # bcrypt 计算放在拿连接之前，避免长时间持有数据库锁
    hashed = hash_password(password)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO users(username, password_hash, is_admin, created_by) VALUES(?,?,?,?)",
            (username, hashed, 1 if is_admin else 0, int(created_by or 0)),
        )
        return cur.lastrowid


def require_admin(user: UserRow) -> None:
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="仅管理员可执行此操作")
