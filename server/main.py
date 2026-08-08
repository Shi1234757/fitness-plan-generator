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
from fastapi.middleware.cors import CORSMiddleware

from server.config import HOST, PORT, CORS_ORIGINS, COOKIE_SECURE
from server.csrf import generate_csrf_token
from server.jinja_setup import jinja_env
from server.routers import auth, body, plan, checkin, diet, history, exercise
from server.dependencies import get_current_user

app = FastAPI(
    title="健身计划生成器",
    version="2.0.0",
    description="多用户健身计划 Web 应用",
)

# CORS — 允许 React 前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件（使用绝对路径，避免依赖启动时的当前工作目录）
app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")

# Jinja2 环境来自 server/jinja_setup.py（避免循环导入）

# 路由注册
app.include_router(auth.router)
app.include_router(body.router)
app.include_router(plan.router)
app.include_router(plan.api_router)
app.include_router(checkin.router)
app.include_router(diet.router)
app.include_router(diet.api_router)
app.include_router(history.router)
app.include_router(exercise.router)
app.include_router(exercise.api_router)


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
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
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
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response


@app.get("/home", response_class=HTMLResponse)
async def home_page(request: Request):
    """主页（需登录）"""
    from server.db_adapter import (
        get_db_adapter, get_body_info, get_checkin_streak, get_checkin_dates,
    )
    from datetime import datetime, timedelta

    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")
    csrf_token = generate_csrf_token()

    # 身体信息 + BMR/TDEE/BMI
    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    metrics = None
    if body_info:
        h = float(body_info["height"]) / 100.0
        w = float(body_info["weight"])
        age = int(body_info["age"])
        gender = body_info["gender"]
        # Mifflin-St Jeor 公式
        bmr = (10 * w + 6.25 * (h * 100) - 5 * age +
               (5 if gender == "男" else -161))
        # 活动系数
        activity_map = {
            "久坐不动": 1.2, "轻度活动": 1.375, "中度活动": 1.55,
            "高度活动": 1.725, "极度活动": 1.9,
        }
        activity = body_info.get("activity_level", "中度活动")
        factor = activity_map.get(activity, 1.55)
        tdee = bmr * factor
        bmi = w / (h * h) if h > 0 else 0
        metrics = {
            "bmr": round(bmr), "tdee": round(tdee), "bmi": round(bmi, 1),
        }

    # 打卡统计
    streak_info = get_checkin_streak(db, user["id"])
    today = datetime.now()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    week_dates = get_checkin_dates(
        db, user["id"],
        week_start.strftime("%Y-%m-%d"),
        week_end.strftime("%Y-%m-%d"),
    )
    week_rate = round(len(week_dates) / 7 * 100)

    response = render_template(request, "home.html", {
        "request": request, "user": user, "csrf_token": csrf_token,
        "body_info": body_info, "metrics": metrics,
        "streak": streak_info.get("streak", 0),
        "checkin_title": streak_info.get("title", "新手上路"),
        "checkin_total": streak_info.get("total", 0),
        "week_rate": week_rate,
    })
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response


# ── 启动 ──────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server.main:app", host=HOST, port=PORT, reload=False)
