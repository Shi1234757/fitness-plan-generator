"""
历史记录路由：展示训练计划生成记录 + 打卡统计与日历
"""
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from datetime import datetime, timedelta

from server.dependencies import get_current_user
from server.csrf import generate_csrf_token
from server.jinja_setup import jinja_env
from server.config import COOKIE_SECURE

router = APIRouter(prefix="/history", tags=["history"])


def _fmt_dt(value) -> str:
    """把数据库时间格式化为可读字符串，兼容 datetime 与 str"""
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)


@router.get("", response_class=HTMLResponse)
async def history_page(request: Request):
    """历史记录页（需登录）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    from server.db_adapter import (
        get_db_adapter, get_plan, get_checkin_streak, get_checkin_dates,
    )
    from server.db_adapter import get_weight_history, get_calorie_history

    db = get_db_adapter()
    plan = get_plan(db, user["id"])
    streak_info = get_checkin_streak(db, user["id"])

    # 体重 & 每日热量变化历史
    weight_history = get_weight_history(db, user["id"], limit=30)
    calorie_history = get_calorie_history(db, user["id"], limit=30)

    # 训练计划目标
    plan_goal = None
    if plan and isinstance(plan.get("plan_data"), dict):
        plan_goal = plan["plan_data"].get("overview", {}).get("goal")
    plan_created = _fmt_dt(plan.get("created_at")) if plan else ""

    # 最近 35 天打卡日历
    today = datetime.now().date()
    start = today - timedelta(days=34)
    dates = get_checkin_dates(db, user["id"], start.isoformat(), today.isoformat())
    checked = set(dates)

    cal_days = []
    for i in range(35):
        d = start + timedelta(days=i)
        cal_days.append({
            "date": d.isoformat(),
            "day": d.day,
            "weekday": ["一", "二", "三", "四", "五", "六", "日"][d.weekday()],
            "checked": d.isoformat() in checked,
            "is_today": d == today,
        })

    csrf_token = generate_csrf_token()
    template = jinja_env.get_template("history.html")
    html = template.render({
        "request": request,
        "user": user,
        "csrf_token": csrf_token,
        "plan": plan,
        "plan_goal": plan_goal,
        "plan_created": plan_created,
        "streak": streak_info.get("streak", 0),
        "total": streak_info.get("total", 0),
        "title": streak_info.get("title", "新手上路"),
        "cal_days": cal_days,
        "weight_history": weight_history,
        "calorie_history": calorie_history,
    })
    response = HTMLResponse(content=html)
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response
