"""
训练计划路由：生成 / 查看 / 重新生成
"""
import json, time, threading
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from server.dependencies import get_current_user
from server.csrf import verify_csrf, generate_csrf_token
from server.jinja_setup import jinja_env
from server.config import COOKIE_SECURE

router = APIRouter(prefix="/plan", tags=["plan"])

# ── API Router (for /api/plan/*) ────────────────────────
api_router = APIRouter(prefix="/api/plan", tags=["plan_api"])

# ── 频率限制 ────────────────────────────────────────────

_rate_limits = {}  # {user_id: last_generate_timestamp}
RATE_LIMIT_SECONDS = 60  # 每用户每分钟最多 1 次

def check_rate_limit(user_id: int) -> tuple[bool, str]:
    """检查频率限制，返回 (允许, 消息)"""
    now = time.time()
    last = _rate_limits.get(user_id, 0)
    elapsed = now - last
    if elapsed < RATE_LIMIT_SECONDS:
        remaining = int(RATE_LIMIT_SECONDS - elapsed)
        return False, f"请等待 {remaining} 秒后再生成"
    _rate_limits[user_id] = now
    return True, ""


# ── 体重变化曲线（SVG 手绘折线图）────────────────────────

CHART_W, CHART_H = 660, 230
CHART_ML, CHART_MR, CHART_MT, CHART_MB = 52, 16, 24, 34


def _build_weight_chart(weight_logs: list) -> dict:
    """根据体重历史（升序）构建 SVG 折线图数据"""
    result = {
        "has_data": bool(weight_logs),
        "width": CHART_W,
        "height": CHART_H,
        "ml": CHART_ML, "mr": CHART_MR, "mt": CHART_MT, "mb": CHART_MB,
        "plot_w": CHART_W - CHART_ML - CHART_MR,
        "plot_h": CHART_H - CHART_MT - CHART_MB,
        "points": [],
        "grid": [],
        "latest_weight": None,
        "first_weight": None,
    }
    if not weight_logs:
        return result

    n = len(weight_logs)
    weights = [float(log["weight"]) for log in weight_logs]
    min_w, max_w = min(weights), max(weights)
    span = max(max_w - min_w, 0.5)
    lo = min_w - span * 0.15
    hi = max_w + span * 0.15

    plot_w = result["plot_w"]
    plot_h = result["plot_h"]

    # 网格线 + Y 轴刻度（4 行）
    for i in range(5):
        ratio = i / 4
        y = CHART_MT + plot_h * ratio
        val = hi - (hi - lo) * ratio
        result["grid"].append({"y": round(y, 1), "val": round(val, 1)})

    # 数据点
    for i, log in enumerate(weight_logs):
        x = CHART_ML + plot_w * (i / (n - 1) if n > 1 else 0.5)
        y = CHART_MT + plot_h * (1 - (float(log["weight"]) - lo) / (hi - lo))
        date_str = str(log["recorded_at"])[:10]
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
            label = f"{d.month}/{d.day}"
        except ValueError:
            label = f"{i + 1}"
        result["points"].append({
            "x": round(x, 1),
            "y": round(y, 1),
            "weight": float(log["weight"]),
            "label": label,
            "is_first": i == 0,
            "is_last": i == n - 1,
            "show_label": i % max(1, n // 6) == 0,
        })

    result["latest_weight"] = float(weight_logs[-1]["weight"])
    result["first_weight"] = float(weight_logs[0]["weight"])
    return result


# ── 页面 ─────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def plan_page(request: Request):
    """训练计划页（需登录）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    from server.db_adapter import get_db_adapter, get_body_info, get_plan, get_setting, get_checkin_streak
    from server.db_adapter import get_weight_history

    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    plan = get_plan(db, user["id"])
    # 体重变化历史（供曲线图渲染，升序排列）
    weight_logs = list(reversed(get_weight_history(db, user["id"], limit=30)))
    weight_chart = _build_weight_chart(weight_logs)

    csrf_token = generate_csrf_token()
    error = request.query_params.get("error", "")
    message = request.query_params.get("message", "")

    # 计算日历数据 + 完整 schedule 供详情渲染
    calendar_days = None
    plan_overview = None
    weekly_schedule = None
    confirmed = False
    daily_reminder = ""
    if plan and plan.get("plan_data"):
        plan_data = plan["plan_data"]
        if isinstance(plan_data, str):
            plan_data = json.loads(plan_data)
        plan_overview = plan_data.get("overview", {})
        weekly_schedule = plan_data.get("weekly_schedule", [])
        confirmed = bool(plan_data.get("confirmed", False))
        daily_reminder = plan_data.get("daily_reminder", "")
        if weekly_schedule:
            calendar_days = _build_calendar_days(weekly_schedule, plan_overview, db, user["id"], plan["id"])

    calendar_dates = [d["date"] for d in calendar_days] if calendar_days else []
    # 打卡统计：连续天数 + 28 天完成率
    streak = 0
    completion_rate = 0
    if calendar_days:
        checked_count = sum(1 for d in calendar_days if d["is_checked"])
        completion_rate = round(checked_count / 28 * 100)
        streak = get_checkin_streak(db, user["id"]).get("streak", 0)
    llm_enabled = get_setting(db, "llm_enabled") == "true"

    template = jinja_env.get_template("plan.html")
    html = template.render({
        "request": request,
        "user": user,
        "csrf_token": csrf_token,
        "error": error,
        "message": message,
        "body_info": body_info,
        "plan": plan,
        "plan_overview": plan_overview,
        "calendar_days": calendar_days,
        "calendar_dates": calendar_dates,
        "weekly_schedule": weekly_schedule,
        "confirmed": confirmed,
        "daily_reminder": daily_reminder,
        "llm_enabled": llm_enabled,
        "streak": streak,
        "completion_rate": completion_rate,
        "weight_logs": weight_logs,
        "weight_chart": weight_chart,
    })
    response = HTMLResponse(content=html)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response


# ── 生成计划 API ────────────────────────────────────────

def _generate_plan_sync(user_id: int, body_info: dict, feedback: str = None):
    """同步生成计划（在后台线程中调用）"""
    from server.db_adapter import get_db_adapter, save_plan, get_all_exercises
    from engine.plan_generator import PlanGenerator

    db = get_db_adapter()
    # 关键：必须把动作库注入生成器，否则每天训练动作(exercises)为空
    exercises = get_all_exercises(db, user_id)
    generator = PlanGenerator()
    generator.set_exercise_library(exercises)
    plan_data = generator.generate_weekly_plan(body_info, feedback)
    plan_data["confirmed"] = False  # 进入审核模式
    save_plan(db, user_id, plan_data)
    return plan_data


def _regenerate_via_llm(body_dict: dict, feedback: str, current_plan: dict, user_id: int = None):
    """通过 LLM 重新生成训练计划（忠实还原原版 _regenerate_plan_via_llm）"""
    import json as _json
    from engine.llm_adapter import LLMAdapter
    from server.db_adapter import get_db_adapter, get_all_exercises
    from engine.plan_generator import PlanGenerator

    db = get_db_adapter()
    adapter = LLMAdapter(db)
    if not adapter.enabled:
        return None

    current_week = (current_plan.get("weekly_schedule", [])[:7] if current_plan else [])

    system_prompt = (
        "你是一位专业的健身教练。用户提供了当前训练计划和修改建议，"
        "你需要返回调整后的7天训练计划JSON。\n\n"
        "规则：\n"
        "- 格式必须与给定结构严格一致\n"
        "- 每天包含: weekday, type, tag, exercises[], note\n"
        "- 每个动作包含: name, sets, reps, rest_seconds, duration, note\n"
        "- type 只能从: 力量, 有氧, 休息, 力量+有氧, 休息+柔韧 中选择\n"
        "- 只返回 JSON，不要其他文字"
    )
    user_prompt = (
        f"用户身体数据：{_json.dumps(body_dict, ensure_ascii=False)}\n\n"
        f"当前训练计划（第一周7天）：\n{_json.dumps(current_week, ensure_ascii=False, indent=2)}\n\n"
        f"用户反馈：{feedback}\n\n"
        f"请返回调整后的7天训练计划JSON数组，每天一个元素。"
    )

    ok, content = adapter.call(system_prompt, user_prompt, temperature=0.7)
    if not ok:
        return None
    parsed = LLMAdapter.extract_json(content)
    if not parsed:
        return None

    if isinstance(parsed, list):
        new_week = parsed[:7]
    elif isinstance(parsed, dict) and "weekly_schedule" in parsed:
        new_week = parsed["weekly_schedule"][:7]
    else:
        return None

    gen = PlanGenerator()
    # 注入动作库：反馈中的器械/肌群替换依赖动作池
    gen.set_exercise_library(get_all_exercises(db, user_id))
    try:
        # 与 generate_weekly_plan 一致：由 activity + BMI 推导训练强度档位（入门/初级/进阶）
        _bmi = PlanGenerator.calculate_bmi(
            float(body_dict.get("weight", 70)),
            float(body_dict.get("height", 175)),
        ).get("value", 22.0)
        _training_intensity = gen._determine_intensity(
            body_dict.get("activity", "中等"), _bmi
        )
        expanded = gen._expand_to_4_weeks(
            new_week, body_dict.get("goal", "减脂"), _training_intensity
        )
    except Exception:
        expanded = new_week

    full = dict(current_plan) if current_plan else {}
    full["weekly_schedule"] = expanded
    full["confirmed"] = False
    return full


@api_router.post("/generate")
async def generate_plan(
    request: Request,
    csrf_token: str = Form(...),
):
    """生成训练计划（需 CSRF + 限流）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)

    from server.db_adapter import get_db_adapter, get_body_info

    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    if not body_info:
        return JSONResponse({"error": "请先填写身体信息"}, status_code=400)

    # 限流
    allowed, msg = check_rate_limit(user["id"])
    if not allowed:
        return JSONResponse({"error": msg}, status_code=429)

    # 构建 PlanGenerator 入参
    body_dict = {
        "height": body_info["height"],
        "weight": body_info["weight"],
        "age": body_info["age"],
        "gender": body_info["gender"],
        "occupation": body_info.get("occupation", ""),
        "activity_level": body_info["activity_level"],
        "deficit_level": body_info.get("deficit_level") or body_info.get("intensity_level") or "标准",
        "goal": body_info["goal"],
        "intensity_level": body_info.get("intensity_level") or body_info.get("deficit_level") or "标准",
    }

    try:
        plan_data = _generate_plan_sync(user["id"], body_dict)
        return JSONResponse({
            "success": True,
            "message": "训练计划生成成功",
            "generated_at": plan_data.get("generated_at", ""),
        })
    except Exception as e:
        error_msg = str(e)
        if "429" in error_msg or "Too Many" in error_msg:
            return JSONResponse({"error": "当前排队人数较多，请稍后再试"}, status_code=429)
        if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            return JSONResponse({"error": "生成服务超时，请稍后重试"}, status_code=504)
        if "json" in error_msg.lower() or "parse" in error_msg.lower():
            return JSONResponse({"error": "生成结果异常，请重试"}, status_code=500)
        return JSONResponse({"error": f"生成失败：{error_msg[:100]}"}, status_code=500)


@api_router.post("/regenerate")
async def regenerate_plan(
    request: Request,
    feedback: str = Form(""),
    use_llm: bool = Form(False),
    csrf_token: str = Form(...),
):
    """带反馈重新生成计划（忠实还原：LLM 开关开启时走 AI 调整，否则关键词匹配）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)

    from server.db_adapter import get_db_adapter, get_body_info, get_plan, save_plan
    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    if not body_info:
        return JSONResponse({"error": "请先填写身体信息"}, status_code=400)

    allowed, msg = check_rate_limit(user["id"])
    if not allowed:
        return JSONResponse({"error": msg}, status_code=429)

    body_dict = {
        "height": body_info["height"], "weight": body_info["weight"],
        "age": body_info["age"], "gender": body_info["gender"],
        "occupation": body_info.get("occupation", ""),
        "activity_level": body_info["activity_level"],
        "deficit_level": body_info.get("deficit_level") or body_info.get("intensity_level") or "标准",
        "goal": body_info["goal"],
        "intensity_level": body_info.get("intensity_level") or body_info.get("deficit_level") or "标准",
    }

    try:
        plan = get_plan(db, user["id"])
        current_plan = plan["plan_data"] if plan and plan.get("plan_data") else None

        new_plan = None
        if use_llm:
            new_plan = _regenerate_via_llm(body_dict, feedback or "", current_plan, user["id"])
        if new_plan is None:
            # LLM 不可用/失败 → 降级关键词匹配
            new_plan = _generate_plan_sync(user["id"], body_dict, feedback or None)
        else:
            new_plan["confirmed"] = False
            save_plan(db, user["id"], new_plan)

        return JSONResponse({"success": True, "message": "计划已重新生成，请审核确认后开始打卡"})
    except Exception as e:
        return JSONResponse({"error": f"生成失败：{str(e)[:100]}"}, status_code=500)


@api_router.post("/confirm")
async def confirm_plan(
    request: Request,
    csrf_token: str = Form(...),
):
    """确认训练计划生效，开启打卡（忠实还原原版 _confirm_plan）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)

    from server.db_adapter import get_db_adapter, get_plan, save_plan
    db = get_db_adapter()
    plan = get_plan(db, user["id"])
    if not plan or not plan.get("plan_data"):
        return JSONResponse({"error": "请先生成训练计划"}, status_code=400)
    plan_data = plan["plan_data"]
    plan_data["confirmed"] = True
    save_plan(db, user["id"], plan_data)
    return JSONResponse({"success": True, "message": "计划已确认，开始打卡吧！"})


@api_router.post("/checkin")
async def checkin_plan(
    request: Request,
    date: str = Form(...),
    csrf_token: str = Form(...),
):
    """训练打卡：按天切换（已打卡则取消）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)
    return _do_checkin(user, date)


@api_router.post("/checkin/json")
async def checkin_json(request: Request):
    """训练打卡 JSON 版（SPA 用 — Bearer Token 自动跳过 CSRF）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    body = await request.json()
    date = body.get("date", "")
    if not date:
        return JSONResponse({"error": "请提供日期"}, status_code=400)

    return _do_checkin(user, date)


def _do_checkin(user: dict, date: str) -> JSONResponse:
    """打卡核心逻辑：按天切换（已打卡则取消）"""
    from server.db_adapter import get_db_adapter, get_plan, toggle_checkin
    db = get_db_adapter()
    plan = get_plan(db, user["id"])
    plan_id = plan["id"] if plan and plan.get("id") else None
    try:
        d = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return JSONResponse({"error": "日期格式错误"}, status_code=400)
    checked, _ = toggle_checkin(db, user["id"], d.isoformat(), plan_id)
    return JSONResponse({
        "success": True,
        "checked": checked,
        "message": "已打卡" if checked else "已取消打卡",
    })


# ── 计划数据 JSON (SPA 用) ────────────────────────────────

@api_router.get("/data")
async def get_plan_data(request: Request):
    """返回计划数据 + 日历天数 + 打卡统计 — 纯 JSON"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    from server.db_adapter import get_db_adapter, get_body_info, get_plan, get_checkin_streak

    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    plan = get_plan(db, user["id"])

    result = {
        "has_plan": False,
        "has_body_info": body_info is not None,
        "calendar_days": None,
        "plan_overview": None,
        "weekly_schedule": None,
        "confirmed": False,
        "daily_reminder": "",
        "streak": 0,
        "completion_rate": 0,
        "plan_id": None,
    }

    if plan and plan.get("plan_data"):
        plan_data = plan["plan_data"]
        if isinstance(plan_data, str):
            plan_data = json.loads(plan_data)
        result["has_plan"] = True
        result["plan_id"] = plan["id"]
        result["plan_overview"] = plan_data.get("overview", {})
        result["weekly_schedule"] = plan_data.get("weekly_schedule", [])
        result["confirmed"] = bool(plan_data.get("confirmed", False))
        result["daily_reminder"] = plan_data.get("daily_reminder", "")

        ws = result["weekly_schedule"]
        if ws:
            calendar_days = _build_calendar_days(ws, result["plan_overview"], db, user["id"], plan["id"])
            result["calendar_days"] = calendar_days
            checked_count = sum(1 for d in calendar_days if d["is_checked"])
            result["completion_rate"] = round(checked_count / 28 * 100)
            streak_info = get_checkin_streak(db, user["id"])
            result["streak"] = streak_info.get("streak", 0) if streak_info else 0

    return JSONResponse(result)


@api_router.get("/export")
async def export_plan_pdf(request: Request):
    """导出训练计划 PDF（服务端生成，触发浏览器下载）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    from server.db_adapter import get_db_adapter, get_plan, get_body_info
    from engine.exporter import Exporter
    from fastapi.responses import Response

    db = get_db_adapter()
    plan = get_plan(db, user["id"])
    if not plan or not plan.get("plan_data"):
        return JSONResponse({"error": "请先生成训练计划"}, status_code=400)

    plan_data = plan["plan_data"]
    body_info = get_body_info(db, user["id"]) or {}
    exporter = Exporter()
    pdf_bytes = exporter.export_plan_pdf_bytes(plan_data, body_info)
    if not pdf_bytes:
        return JSONResponse({"error": "导出失败，请检查服务器是否安装 fpdf"}, status_code=500)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=training_plan.pdf"},
    )


# ── 日历构建辅助 ────────────────────────────────────────

def _build_calendar_days(schedule, overview, db, user_id, plan_id):
    """将 28 天训练数据转为日历展示用数组"""
    from server.db_adapter import fetchall as db_fetchall

    start_str = overview.get("calendar_start", "")
    try:
        base = datetime.strptime(start_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        today = datetime.now().date()
        base = today - timedelta(days=today.weekday())

    # 获取已打卡日期
    try:
        end_date = base + timedelta(days=27)
        rows = db_fetchall(db,
            "SELECT completed_at FROM workout_log "
            "WHERE user_id = %s AND plan_id = %s "
            "AND completed_at >= %s AND completed_at <= %s",
            (user_id, plan_id, base.isoformat(), end_date.isoformat()),
        )
        checked_dates = {r["completed_at"] for r in rows if r["completed_at"]}
    except Exception:
        checked_dates = set()

    # 颜色映射
    color_map = {
        "力量": "strength",
        "有氧": "cardio",
        "力量+有氧": "mixed",
        "休息": "rest",
        "休息+柔韧": "rest",
    }

    days = []
    today = datetime.now().date()
    for i in range(28):
        d = base + timedelta(days=i)
        s = schedule[i] if i < len(schedule) else {}
        tag = s.get("tag", "休息")
        days.append({
            "date": d.isoformat(),
            "day": d.day,
            "weekday": _weekday_short(d.weekday()),
            "week_label": s.get("week_label", ""),
            "type": tag,
            "color": color_map.get(tag, "rest"),
            "is_checked": d.isoformat() in checked_dates or str(d) in checked_dates,
            "is_today": d == today,
        })
    return days


def _weekday_short(wd: int) -> str:
    return ["一", "二", "三", "四", "五", "六", "日"][wd]
