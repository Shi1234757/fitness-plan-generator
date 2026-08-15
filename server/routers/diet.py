"""
饮食推荐路由：根据身体信息生成每日/每周食谱
- 规则引擎（engine.diet_generator）离线生成基础计划，保存到 diets 表
- 若已在 settings 表配置 llm_api_key 且 llm_enabled=true，则额外生成一句 AI 主厨建议，
  并支持「反馈→AI 重新生成」（忠实还原原版训练计划的 AI 调整交互）
"""
import json
import time
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from server.dependencies import get_current_user
from server.csrf import verify_csrf, generate_csrf_token
from server.jinja_setup import jinja_env
from server.config import COOKIE_SECURE
from config import DEFICIT_FACTORS, DEFICIT_BOUNDS, SURPLUS_BY_INTENSITY, MIN_CALORIES

router = APIRouter(prefix="/diet", tags=["diet"])
api_router = APIRouter(prefix="/api/diet", tags=["diet_api"])

ACTIVITY_FACTOR = {
    "久坐不动": 1.2, "轻度活动": 1.375, "中度活动": 1.55,
    "高度活跃": 1.725, "极度活跃": 1.9,
}

MEAL_LABELS = {
    "breakfast": "🌅 早餐",
    "lunch": "☀️ 午餐",
    "dinner": "🌙 晚餐",
    "snacks": "🍎 加餐",
}

# ── 每日热量摄入曲线（SVG 手绘折线图）───────────────────
CAL_CHART_W, CAL_CHART_H = 660, 240
CAL_ML, CAL_MR, CAL_MT, CAL_MB = 52, 16, 26, 40


def _build_calorie_chart(week_days: list, target_calories: float) -> dict:
    """根据本周 7 天热量数据构建 SVG 折线图（含目标热量参考线）"""
    plot_w = CAL_CHART_W - CAL_ML - CAL_MR
    plot_h = CAL_CHART_H - CAL_MT - CAL_MB

    values = [float(d["calories"]) for d in week_days]
    max_val = max(values + [target_calories]) * 1.15
    if max_val <= 0:
        max_val = target_calories or 1000
    hi = max_val
    lo = 0.0

    grid = []
    for i in range(5):
        ratio = i / 4
        y = CAL_MT + plot_h * ratio
        val = hi - (hi - lo) * ratio
        grid.append({"y": round(y, 1), "val": round(val)})

    points = []
    for i, d in enumerate(week_days):
        x = CAL_ML + plot_w * (i / 6)
        y = CAL_MT + plot_h * (1 - (float(d["calories"]) - lo) / (hi - lo))
        points.append({
            "x": round(x, 1),
            "y": round(y, 1),
            "calories": int(float(d["calories"])),
            "label": d["label"],
            "weekday": d["weekday"],
            "has_data": float(d["calories"]) > 0,
            "is_last": i == len(week_days) - 1,
        })

    target_y = 0.0
    if target_calories > 0:
        target_y = CAL_MT + plot_h * (1 - (target_calories - lo) / (hi - lo))

    return {
        "width": CAL_CHART_W,
        "height": CAL_CHART_H,
        "ml": CAL_ML, "mr": CAL_MR, "mt": CAL_MT, "mb": CAL_MB,
        "plot_w": plot_w,
        "plot_h": plot_h,
        "grid": grid,
        "points": points,
        "target": round(target_calories),
        "target_y": round(target_y, 1),
        "has_any": any(p["has_data"] for p in points),
    }

# ── 频率限制 ────────────────────────────────────────────
_rate_limits = {}
RATE_LIMIT_SECONDS = 60


def check_rate_limit(user_id: int) -> tuple[bool, str]:
    now = time.time()
    last = _rate_limits.get(user_id, 0)
    elapsed = now - last
    if elapsed < RATE_LIMIT_SECONDS:
        return False, f"请等待 {int(RATE_LIMIT_SECONDS - elapsed)} 秒后再生成"
    _rate_limits[user_id] = now
    return True, ""


# ── 目标热量计算（与训练计划引擎一致）─────────────────────

def compute_target_calories(body_info: dict):
    """返回 (tdee, target) 整数元组"""
    h = float(body_info["height"]) / 100.0
    w = float(body_info["weight"])
    age = int(body_info["age"])
    gender = body_info.get("gender", "男")
    bmr = (10 * w + 6.25 * (h * 100) - 5 * age + (5 if gender == "男" else -161))
    activity = body_info.get("activity_level", "中度活动")
    tdee = bmr * ACTIVITY_FACTOR.get(activity, 1.55)
    goal = body_info.get("goal", "减脂")
    intensity = body_info.get("intensity_level") or body_info.get("deficit_level") or "标准"

    if goal == "减脂":
        factor = DEFICIT_FACTORS.get(intensity, 7.0)
        lo, hi = DEFICIT_BOUNDS.get(intensity, (350, 900))
        deficit = max(lo, min(int(w * factor), hi))
        target = tdee - deficit
    elif goal == "增肌":
        target = tdee + SURPLUS_BY_INTENSITY.get(intensity, 400)
    else:
        target = tdee

    target = max(int(target), MIN_CALORIES)
    return int(tdee), target


def parse_dietary_prefs(raw: str) -> dict:
    """把身体信息里存储的忌口字符串解析为 {标签: True} 字典"""
    import re
    if not raw:
        return {}
    parts = re.split(r"[,，、;；\s]+", raw.strip())
    return {p.strip(): True for p in parts if p.strip()}


def _build_diet_body(body_info: dict):
    """根据身体信息构造 DietGenerator 入参，并返回 (diet_body, tdee, target)"""
    tdee, target = compute_target_calories(body_info)
    goal = body_info.get("goal", "减脂")
    intensity = body_info.get("intensity_level") or body_info.get("deficit_level") or "标准"
    gender = body_info.get("gender", "男")
    prefs = parse_dietary_prefs(body_info.get("dietary_prefs", ""))
    diet_body = {
        "target_daily_calories": target,
        "intensity_level": intensity,
        "goal": goal,
        "dietary_prefs": prefs,
        "gender": gender,
    }
    return diet_body, tdee, target


# ── 生成基础饮食计划（规则引擎，离线）─────────────────────

def _generate_diet_sync(user_id: int, body_info: dict) -> dict:
    """同步生成并保存基础饮食计划，返回 diet_data"""
    from server.db_adapter import get_db_adapter, save_diet
    from engine.diet_generator import DietGenerator

    db = get_db_adapter()
    diet_body, tdee, target = _build_diet_body(body_info)
    generator = DietGenerator()
    diet = generator.generate_diet_plan(diet_body)
    # 附加 AI 主厨建议（有 key 才调用，不影响基础计划）
    _attach_ai_advice(db, body_info, diet, tdee, target)
    save_diet(db, user_id, diet)
    return diet


def _attach_ai_advice(db, body_info: dict, diet: dict, tdee: int, target: int):
    """调用 LLM 生成一句个性化建议，写入 diet['ai_advice']/['ai_highlight']（失败则留空）"""
    try:
        from engine.llm_adapter import LLMAdapter
        adapter = LLMAdapter(db)
        if not adapter.enabled:
            diet["ai_advice"] = ""
            diet["ai_highlight"] = ""
            return
        goal = body_info.get("goal", "减脂")
        overview = diet.get("overview", {})
        prefs = list(parse_dietary_prefs(body_info.get("dietary_prefs", "")).keys())
        day1 = diet.get("weekly_diets", [None])[0]
        meals_summary = ""
        if day1:
            parts = []
            for mk in ["breakfast", "lunch", "dinner", "snacks"]:
                foods = day1["meals"][mk]["foods"]
                names = "、".join(f["name"] for f in foods) or "—"
                parts.append(f"{MEAL_LABELS[mk].split(' ', 1)[-1]}({names})")
            meals_summary = "；".join(parts)
        ok, content = adapter.call(
            system_prompt=(
                "你是一名专业健身营养师。根据用户的身体数据和规则引擎生成的食谱，"
                "给出个性化、口语化、鼓励性的中文建议。只输出 JSON，格式："
                "{\"advice\": \"2-3 句个性化建议\", "
                "\"highlight\": \"一道推荐的今日亮点菜（含简单做法一句话）\"}。"
            ),
            user_prompt=(
                f"用户目标：{goal}；每日目标热量：{target}kcal；"
                f"宏量素：蛋白{overview.get('protein_g')}g/"
                f"碳水{overview.get('carbs_g')}g/"
                f"脂肪{overview.get('fat_g')}g；"
                f"忌口：{', '.join(prefs) or '无'}。"
                f"规则引擎首日食谱：{meals_summary}。"
            ),
            temperature=0.8,
        )
        if ok:
            parsed = LLMAdapter.extract_json(content)
            if parsed and isinstance(parsed, dict):
                diet["ai_advice"] = (parsed.get("advice") or "").strip()
                diet["ai_highlight"] = (parsed.get("highlight") or "").strip()
            else:
                diet["ai_advice"] = content.strip().strip('"').strip()
                diet["ai_highlight"] = ""
        else:
            diet["ai_advice"] = ""
            diet["ai_highlight"] = ""
    except Exception:
        diet["ai_advice"] = ""
        diet["ai_highlight"] = ""


# ── 通过 LLM 反馈重新生成饮食计划 ────────────────────────

def _regenerate_diet_via_llm(body_info: dict, feedback: str, current_diet: dict, user_id: int = None):
    """根据反馈用 LLM 调整 7 天食谱，返回新的 diet_data 或 None（不可用时回退）"""
    from server.db_adapter import get_db_adapter, save_diet
    from engine.llm_adapter import LLMAdapter

    db = get_db_adapter()
    adapter = LLMAdapter(db)
    if not adapter.enabled:
        return None

    current_week = (current_diet.get("weekly_diets", [])[:7] if current_diet else [])

    system_prompt = (
        "你是一位专业健身营养师。用户提供了当前一周食谱和饮食调整建议，"
        "你需要返回调整后的 7 天饮食计划 JSON（保持结构一致）。\n\n"
        "规则：\n"
        "- 每天是一个对象，包含: day(星期描述), day_total(整数 kcal), "
        "meals{breakfast,lunch,dinner,snacks}，每个 meal 含 foods 数组，"
        "每个食物: {name, amount, calories(数字字符串), note}\n"
        "- 总热量需贴近用户目标，忌口必须规避\n"
        "- 只返回 JSON 数组，不要其他文字"
    )
    user_prompt = (
        f"用户目标：{body_info.get('goal', '减脂')}；"
        f"每日目标热量：{body_info.get('target_daily_calories', 2000)}kcal；"
        f"忌口：{', '.join(list(parse_dietary_prefs(body_info.get('dietary_prefs', '')).keys())) or '无'}。\n\n"
        f"当前食谱（首日 7 天）：\n{json.dumps(current_week, ensure_ascii=False, indent=2)}\n\n"
        f"用户反馈：{feedback}\n\n"
        f"请返回调整后的 7 天食谱 JSON 数组，每天一个元素。"
    )

    ok, content = adapter.call(system_prompt, user_prompt, temperature=0.7)
    if not ok:
        return None
    parsed = LLMAdapter.extract_json(content)
    if not parsed:
        return None

    if isinstance(parsed, list):
        new_week = parsed[:7]
    elif isinstance(parsed, dict) and "weekly_diets" in parsed:
        new_week = parsed["weekly_diets"][:7]
    else:
        return None

    # 重新计算每日 day_total，并复用原 overview
    for d in new_week:
        total = 0
        for mk in ["breakfast", "lunch", "dinner", "snacks"]:
            for f in d.get("meals", {}).get(mk, {}).get("foods", []):
                try:
                    total += int(float(f.get("calories", 0) or 0))
                except (ValueError, TypeError):
                    pass
        d["day_total"] = total

    full = dict(current_diet) if current_diet else {}
    full["weekly_diets"] = new_week
    # 重新生成 AI 建议
    tdee = body_info.get("tdee")
    target = body_info.get("target_daily_calories")
    _attach_ai_advice(db, body_info, full, tdee or 0, target or 0)
    return full


# ── 页面 ─────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def diet_page(request: Request):
    """饮食推荐页（需登录，需先填写身体信息）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    from server.db_adapter import get_db_adapter, get_body_info, get_diet

    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    if not body_info:
        from urllib.parse import urlencode
        return RedirectResponse(
            url=f"/body?{urlencode({'error': '请先填写身体信息后再查看饮食推荐'})}",
            status_code=303,
        )

    tdee, target = compute_target_calories(body_info)
    goal = body_info.get("goal", "减脂")
    intensity = body_info.get("intensity_level") or body_info.get("deficit_level") or "标准"
    prefs = list(parse_dietary_prefs(body_info.get("dietary_prefs", "")).keys())

    diet_row = get_diet(db, user["id"])
    diet = diet_row["diet_data"] if diet_row and diet_row.get("diet_data") else None

    csrf_token = generate_csrf_token()
    # 打卡统计：饮食连续天数 + 今日是否已打卡
    from server.db_adapter import get_diet_checkin_streak
    diet_streak = get_diet_checkin_streak(db, user["id"])
    today_str = datetime.now().date().isoformat()
    diet_checked_today = bool(db.fetchone(
        "SELECT 1 FROM diet_log WHERE user_id = %s AND date_str = %s AND meal_key = 'day' LIMIT 1",
        (user["id"], today_str),
    ))
    # 饮食打卡日历（28 天，与训练页窗口一致）
    diet_calendar_days = _build_diet_calendar_days(db, user["id"], diet_row.get("id")) if diet_row else None

    # 本周 7 天每日热量摄入（供曲线图渲染）
    from server.db_adapter import get_calorie_logs_in_range
    today = datetime.now().date()
    week_monday = today - timedelta(days=today.weekday())
    week_days = [week_monday + timedelta(days=i) for i in range(7)]
    cal_logs = get_calorie_logs_in_range(
        db, user["id"], week_days[0].isoformat(), week_days[-1].isoformat()
    )
    cal_map = {log["date_str"]: log["calories"] for log in cal_logs}
    calorie_week_days = [
        {
            "date": d.isoformat(),
            "label": f"{d.month}/{d.day}",
            "weekday": _weekday_short(d.weekday()),
            "calories": round(cal_map.get(d.isoformat(), 0.0)),
        }
        for d in week_days
    ]
    calorie_chart = _build_calorie_chart(calorie_week_days, float(target))

    template = jinja_env.get_template("diet.html")
    html = template.render({
        "request": request,
        "user": user,
        "csrf_token": csrf_token,
        "goal": goal,
        "intensity": intensity,
        "tdee": tdee,
        "target": target,
        "prefs": prefs,
        "diet": diet,
        "has_diet": diet is not None,
        "meal_labels": MEAL_LABELS,
        "ai_advice": diet.get("ai_advice", "") if diet else "",
        "ai_highlight": diet.get("ai_highlight", "") if diet else "",
        "diet_streak": diet_streak,
        "diet_checked_today": diet_checked_today,
        "diet_calendar_days": diet_calendar_days,
        "calorie_week_days": calorie_week_days,
        "calorie_chart": calorie_chart,
    })
    response = HTMLResponse(content=html)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response


# ── 生成 / 重新生成 API ──────────────────────────────────

@api_router.post("/generate")
async def generate_diet(
    request: Request,
    csrf_token: str = Form(...),
):
    """生成基础饮食计划（需 CSRF + 限流）"""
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

    allowed, msg = check_rate_limit(user["id"])
    if not allowed:
        return JSONResponse({"error": msg}, status_code=429)

    try:
        _generate_diet_sync(user["id"], body_info)
        return JSONResponse({"success": True, "message": "饮食计划生成成功"})
    except Exception as e:
        return JSONResponse({"error": f"生成失败：{str(e)[:100]}"}, status_code=500)


@api_router.post("/regenerate")
async def regenerate_diet(
    request: Request,
    feedback: str = Form(""),
    use_llm: bool = Form(True),
    csrf_token: str = Form(...),
):
    """带反馈重新生成饮食计划（忠实还原：LLM 开启时走 AI 调整，否则回退基础重生成）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)

    from server.db_adapter import get_db_adapter, get_body_info, get_diet, save_diet
    db = get_db_adapter()
    body_info = get_body_info(db, user["id"])
    if not body_info:
        return JSONResponse({"error": "请先填写身体信息"}, status_code=400)

    allowed, msg = check_rate_limit(user["id"])
    if not allowed:
        return JSONResponse({"error": msg}, status_code=429)

    diet_row = get_diet(db, user["id"])
    current = diet_row["diet_data"] if diet_row and diet_row.get("diet_data") else None

    try:
        new_diet = None
        if use_llm:
            # 为 LLM 准备完整 body（含目标热量）
            diet_body, tdee, target = _build_diet_body(body_info)
            llm_body = dict(body_info)
            llm_body["tdee"] = tdee
            llm_body["target_daily_calories"] = target
            new_diet = _regenerate_diet_via_llm(llm_body, feedback or "", current, user["id"])
        if new_diet is None:
            new_diet = _generate_diet_sync(user["id"], body_info)  # 回退：基础重生成
        else:
            save_diet(db, user["id"], new_diet)
        return JSONResponse({"success": True, "message": "饮食计划已根据建议重新生成"})
    except Exception as e:
        return JSONResponse({"error": f"生成失败：{str(e)[:100]}"}, status_code=500)


@api_router.post("/checkin")
async def checkin_diet(
    request: Request,
    date: str = Form(...),
    csrf_token: str = Form(...),
):
    """饮食打卡：按天切换（已打卡则取消）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)
    from server.db_adapter import get_db_adapter, get_diet, toggle_diet_checkin
    from server.db_adapter import add_daily_calorie, get_day_total_calories
    db = get_db_adapter()
    diet_row = get_diet(db, user["id"])
    diet_plan_id = diet_row["id"] if diet_row and diet_row.get("id") else None
    diet_data = diet_row["diet_data"] if diet_row and diet_row.get("diet_data") else None
    try:
        d = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return JSONResponse({"error": "日期格式错误"}, status_code=400)
    checked, _ = toggle_diet_checkin(db, user["id"], d.isoformat(), diet_plan_id)
    # 按计划热量累计当日摄入：打卡计入，取消扣减
    day_total = get_day_total_calories(diet_data, d.isoformat()) if diet_data else 0.0
    if day_total:
        add_daily_calorie(
            db, user["id"], d.isoformat(),
            day_total if checked else -day_total,
            source="diet",
        )
    return JSONResponse({
        "success": True,
        "checked": checked,
        "message": "已打卡" if checked else "已取消打卡",
    })


def _weekday_short(wd: int) -> str:
    return ["一", "二", "三", "四", "五", "六", "日"][wd]


def _build_diet_calendar_days(db, user_id, diet_plan_id=None):
    """将 28 天饮食打卡数据转为日历展示用数组（窗口与训练页一致：本周一起 28 天）"""
    from datetime import datetime, timedelta
    from server.db_adapter import fetchall as db_fetchall

    today = datetime.now().date()
    base = today - timedelta(days=today.weekday())
    end_date = base + timedelta(days=27)

    try:
        rows = db_fetchall(db,
            "SELECT date_str FROM diet_log WHERE user_id = %s "
            "AND date_str >= %s AND date_str <= %s",
            (user_id, base.isoformat(), end_date.isoformat()))
        checked_dates = {r["date_str"] for r in rows if r["date_str"]}
    except Exception:
        checked_dates = set()

    days = []
    for i in range(28):
        d = base + timedelta(days=i)
        days.append({
            "date": d.isoformat(),
            "day": d.day,
            "weekday": _weekday_short(d.weekday()),
            "type": "饮食",
            "color": "diet",
            "is_checked": d.isoformat() in checked_dates,
            "is_today": d == today,
        })
    return days
