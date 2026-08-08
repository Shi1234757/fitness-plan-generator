"""
认证路由：注册 / 登录 / 登出 / 当前用户
"""
import re

from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse

from server.config import (
    MIN_USERNAME_LENGTH, MAX_USERNAME_LENGTH,
    MIN_PASSWORD_LENGTH, PASSWORD_REQUIRE_LETTER, PASSWORD_REQUIRE_DIGIT,
    COOKIE_SECURE,
)
from server.db_adapter import get_db_adapter, create_user, authenticate_user
from server.dependencies import create_access_token, get_current_user, COOKIE_NAME
from server.csrf import verify_csrf
from server.models import TokenResponse, UserInfo, MessageResponse, LoginRequest, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])


# ── 输入校验 ────────────────────────────────────────────

def validate_username(username: str) -> str | None:
    """校验用户名，返回错误信息或 None"""
    if not username or not username.strip():
        return "用户名不能为空"
    username = username.strip()
    if len(username) < MIN_USERNAME_LENGTH:
        return f"用户名至少 {MIN_USERNAME_LENGTH} 位"
    if len(username) > MAX_USERNAME_LENGTH:
        return f"用户名最多 {MAX_USERNAME_LENGTH} 位"
    if not re.match(r'^[\w\u4e00-\u9fff]+$', username):
        return "用户名只能包含中文、字母、数字和下划线"
    return None


def validate_password(password: str) -> str | None:
    """校验密码强度，返回错误信息或 None"""
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        return f"密码至少 {MIN_PASSWORD_LENGTH} 位"
    has_letter = bool(re.search(r'[a-zA-Z]', password))
    has_digit = bool(re.search(r'\d', password))
    if PASSWORD_REQUIRE_LETTER and not has_letter:
        return "密码必须包含至少一个字母"
    if PASSWORD_REQUIRE_DIGIT and not has_digit:
        return "密码必须包含至少一个数字"
    return None


# ── 注册 ────────────────────────────────────────────────

@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str = Form(...),
):
    # CSRF
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return _error_response(request, "register", "安全校验失败，请刷新页面重试")

    # 校验
    error = validate_username(username)
    if error:
        return _error_response(request, "register", error)

    error = validate_password(password)
    if error:
        return _error_response(request, "register", error)

    if password != confirm_password:
        return _error_response(request, "register", "两次密码不一致")

    db = get_db_adapter()
    try:
        user_id = create_user(db, username.strip(), password)
    except ValueError as e:
        return _error_response(request, "register", str(e))

    # 注册成功 → 直接签发 JWT 并跳转主页
    token = create_access_token(user_id, username.strip())
    response = RedirectResponse(url="/home", status_code=303)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=86400,
    )
    return response


# ── 登录 ────────────────────────────────────────────────

@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
):
    # CSRF
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return _error_response(request, "login", "安全校验失败，请刷新页面重试")

    db = get_db_adapter()
    user = authenticate_user(db, username.strip(), password)
    if not user:
        return _error_response(request, "login", "用户名或密码错误")

    token = create_access_token(user["id"], user["username"])
    response = RedirectResponse(url="/home", status_code=303)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=86400,
    )
    return response


# ── JSON 注册（SPA 用）────────────────────────────────────

@router.post("/json/register", response_model=TokenResponse)
async def json_register(body: RegisterRequest):
    """JSON 注册接口 — 返回 JWT Token（不写 Cookie，由前端自行存储）"""
    error = validate_username(body.username)
    if error:
        raise HTTPException(status_code=400, detail=error)

    error = validate_password(body.password)
    if error:
        raise HTTPException(status_code=400, detail=error)

    db = get_db_adapter()
    try:
        user_id = create_user(db, body.username.strip(), body.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    token = create_access_token(user_id, body.username.strip())
    return TokenResponse(access_token=token, username=body.username.strip())


# ── JSON 登录（SPA 用）────────────────────────────────────

@router.post("/json/login", response_model=TokenResponse)
async def json_login(body: LoginRequest):
    """JSON 登录接口 — 返回 JWT Token（不写 Cookie，由前端自行存储）"""
    db = get_db_adapter()
    user = authenticate_user(db, body.username.strip(), body.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_access_token(user["id"], user["username"])
    return TokenResponse(access_token=token, username=user["username"])


# ── 登出 ────────────────────────────────────────────────

@router.post("/logout")
async def logout():
    response = RedirectResponse(url="/auth/login", status_code=303)
    response.delete_cookie(COOKIE_NAME)
    response.delete_cookie("csrf_token")
    return response


# ── 当前用户 ────────────────────────────────────────────

@router.get("/me", response_model=UserInfo)
async def me(user: dict = Depends(get_current_user)):
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return UserInfo(id=user["id"], username=user["username"])


# ── 辅助 ────────────────────────────────────────────────

def _error_response(request: Request, page: str, message: str):
    """返回带错误信息的重定向（通过 query string 携带）"""
    from urllib.parse import urlencode
    params = urlencode({"error": message})
    return RedirectResponse(url=f"/auth/{page}?{params}", status_code=303)
