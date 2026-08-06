"""
CSRF 防护
- 页面 GET 时：生成 token → 写入 Cookie + 传入模板（隐藏域）
- 表单 POST 时：对比 Cookie 与表单字段中的 token
"""
import secrets

from fastapi import Request, HTTPException
from fastapi.responses import Response

CSRF_COOKIE = "csrf_token"
CSRF_FORM_FIELD = "csrf_token"
CSRF_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response) -> str:
    """生成 CSRF token 并写入 Cookie，返回 token 供模板使用"""
    token = generate_csrf_token()
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,  # 阶段三改为 True
        max_age=86400,
    )
    return token


def verify_csrf(request: Request, form_token: str = "") -> None:
    """校验 CSRF token。Cookie 与表单字段必须一致。"""
    cookie_token = request.cookies.get(CSRF_COOKIE)
    if not cookie_token or not form_token:
        raise HTTPException(status_code=403, detail="缺少 CSRF Token")
    if not secrets.compare_digest(cookie_token, form_token):
        raise HTTPException(status_code=403, detail="CSRF Token 不匹配")
