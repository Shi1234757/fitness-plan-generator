"""
FastAPI 主入口
"""
import sys, os

# 确保项目根目录在 sys.path 中
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse

from jinja2 import Environment, FileSystemLoader

from server.config import HOST, PORT
from server.csrf import generate_csrf_token
from server.routers import auth
from server.dependencies import get_current_user

app = FastAPI(
    title="健身计划生成器",
    version="2.0.0",
    description="多用户健身计划 Web 应用",
)

# 静态文件
app.mount("/static", StaticFiles(directory="static"), name="static")

# Jinja2 环境 — 直接用 Environment + FileSystemLoader
# （不用 Starlette 的 Jinja2Templates，Python 3.14 下 LRUCache 有兼容问题）
jinja_env = Environment(
    loader=FileSystemLoader(os.path.join(ROOT, "templates")),
    autoescape=True,
)

# 路由注册
app.include_router(auth.router)


# ── 模板渲染辅助 ──────────────────────────────────────

def render_template(request: Request, template_name: str, context: dict) -> HTMLResponse:
    """渲染 Jinja2 模板，返回 HTMLResponse"""
    template = jinja_env.get_template(template_name)
    html = template.render(context)
    return HTMLResponse(content=html)


# ── 页面路由 ──────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """首页：已登录跳转到主页，未登录跳转到登录页"""
    user = await get_current_user(request)
    if user:
        return RedirectResponse(url="/home")
    return RedirectResponse(url="/auth/login")


@app.get("/auth/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """登录页"""
    error = request.query_params.get("error", "")
    csrf_token = generate_csrf_token()
    response = render_template(request, "auth/login.html", {
        "request": request, "error": error, "csrf_token": csrf_token
    })
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=False, max_age=86400,
    )
    return response


@app.get("/auth/register", response_class=HTMLResponse)
async def register_page(request: Request):
    """注册页"""
    error = request.query_params.get("error", "")
    csrf_token = generate_csrf_token()
    response = render_template(request, "auth/register.html", {
        "request": request, "error": error, "csrf_token": csrf_token
    })
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=False, max_age=86400,
    )
    return response


@app.get("/home", response_class=HTMLResponse)
async def home_page(request: Request):
    """主页（需登录）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")
    csrf_token = generate_csrf_token()
    response = render_template(request, "home.html", {
        "request": request, "user": user, "csrf_token": csrf_token
    })
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=False, max_age=86400,
    )
    return response


# ── 启动 ──────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.main:app", host=HOST, port=PORT, reload=True)
