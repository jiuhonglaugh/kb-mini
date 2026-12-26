"""凭证生成与校验：bcrypt 密码、JWT（网页 cookie）、API Token（MCP）。"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from ..config import settings
from ..database import get_db
from .common import TOKEN_PREFIX, UserRow


def _pw_bytes(password: str) -> bytes:
    # bcrypt 只处理前 72 字节
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_pw_bytes(password), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_jwt(user_id: int, username: str) -> str:
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub": str(user_id),
        "usr": username,
        "iat": now,
        "exp": now + timedelta(hours=settings.jwt_expire_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_jwt(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_api_token(user_id: int, name: str) -> tuple[str, str]:
    """返回 (明文token, 前缀)。明文只此一次可见。"""
    raw = secrets.token_urlsafe(32)
    token = f"{TOKEN_PREFIX}{raw}"
    prefix = f"{TOKEN_PREFIX}{raw[:8]}"
    with get_db() as conn:
        conn.execute(
            "INSERT INTO api_tokens(user_id, name, token_hash, prefix) VALUES(?,?,?,?)",
            (user_id, name, _token_hash(token), prefix),
        )
    return token, prefix


def resolve_api_token(token: str) -> UserRow | None:
    """校验 token，返回对应用户行；顺带更新 last_used_at。"""
    with get_db() as conn:
        row = conn.execute(
            """SELECT t.id AS tid, t.revoked, u.*
               FROM api_tokens t JOIN users u ON u.id = t.user_id
               WHERE t.token_hash = ?""",
            (_token_hash(token),),
        ).fetchone()
        if row is None or row["revoked"] or row["disabled"]:
            return None
        conn.execute(
            "UPDATE api_tokens SET last_used_at=datetime('now') WHERE id=?",
            (row["tid"],),
        )
        return dict(row)
