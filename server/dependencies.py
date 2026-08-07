"""
JWT 鉴权依赖
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request, Depends, HTTPException
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt

from server.config import JWT_SECRET, JWT_ALGORITHM, JWT_ACCESS_TOKEN_EXPIRE_MINUTES
from server.db_adapter import get_db_adapter, get_user_by_id

COOKIE_NAME = "fitness_token"


def create_access_token(user_id: int, username: str) -> str:
    """签发 JWT"""
    expire = datetime.now(timezone.utc) + timedelta(minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    """解析 JWT，失败返回 None"""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        return None


async def get_current_user(request: Request):
    """
    从 Cookie 或 Authorization Bearer 头中提取 JWT，返回当前用户。
    SPA 模式传 Bearer Token，SSR 模式传 Cookie。
    未登录返回 None（路由自行处理重定向）。
    """
    token = None

    # 优先检查 Authorization: Bearer 头（SPA / 移动端模式）
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]

    # 回退到 Cookie（SSR 模式）
    if not token:
        token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None

    payload = decode_token(token)
    if not payload:
        return None

    user_id = int(payload.get("sub", 0))
    if not user_id:
        return None

    db = get_db_adapter()
    user = get_user_by_id(db, user_id)
    return user


def login_required(request: Request):
    """
    注入到 Jinja2 模板：判断用户是否已登录。
    页面渲染时调用 — 未登录返回 False，已登录返回 user 字典。
    """
    return None  # 实际由模板中调用 get_current_user
