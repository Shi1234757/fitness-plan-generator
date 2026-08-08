"""
身体信息路由：录入 / 查看 / 更新
"""
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from server.dependencies import get_current_user
from server.csrf import verify_csrf, generate_csrf_token
from server.jinja_setup import jinja_env
from server.config import COOKIE_SECURE

router = APIRouter(prefix="/body", tags=["body_info"])

# ── 校验规则 ────────────────────────────────────────────

def validate_body_info(height_str, weight_str, age_str, gender, goal, intensity):
    errors = []
    try:
        h = float(height_str)
        if h < 100 or h > 250:
            errors.append("身高需在 100-250 cm 范围内")
    except (ValueError, TypeError):
        errors.append("请输入有效身高")

    try:
        w = float(weight_str)
        if w < 30 or w > 300:
            errors.append("体重需在 30-300 kg 范围内")
    except (ValueError, TypeError):
        errors.append("请输入有效体重")

    try:
        a = int(age_str)
        if a < 10 or a > 100:
            errors.append("年龄需在 10-100 范围内")
    except (ValueError, TypeError):
        errors.append("请输入有效年龄")

    if gender not in ("男", "女"):
        errors.append("请选择性别")

    if goal not in ("减脂", "增肌", "维持"):
        errors.append("请选择训练目标")

    if intensity not in ("温和", "标准", "激进"):
        errors.append("请选择训练强度")

    # BMI 极端值警告
    if not errors:
        h_m = h / 100
        bmi = w / (h_m * h_m)
        if bmi < 15 or bmi > 40:
            errors.append(f"您的 BMI 为 {bmi:.1f}，超出常规范围，建议咨询医生")

    return errors


# ── 页面 ─────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
async def body_info_page(request: Request):
    """身体信息页（需登录）"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    from server.db_adapter import get_db_adapter, get_body_info
    db = get_db_adapter()
    info = get_body_info(db, user["id"])

    csrf_token = generate_csrf_token()
    error = request.query_params.get("error", "")
    success = request.query_params.get("success", "")
    # 是否处于编辑模式：?edit=1 且已有身体信息时进入表单（预填）
    edit_mode = request.query_params.get("edit") == "1" and info is not None

    # 预填数据（编辑时回显已有值）
    initial = {}
    if info is not None:
        initial = {
            "height": info.height,
            "weight": info.weight,
            "age": info.age,
            "gender": info.gender or "男",
            "occupation": info.occupation or "",
            "activityLevel": info.activity_level or "久坐不动",
            "goal": info.goal if info.goal in ("减脂", "增肌", "维持") else "减脂",
            "intensity": info.intensity_level or "标准",
            "dietaryPrefs": info.dietary_prefs or "",
        }
    import json
    initial_json = json.dumps(initial, ensure_ascii=False)

    template = jinja_env.get_template("body_info.html")
    html = template.render({
        "request": request,
        "user": user,
        "csrf_token": csrf_token,
        "error": error,
        "success": success,
        "body_info": info,
        "edit_mode": edit_mode,
        "initial": initial,
        "initial_json": initial_json,
        "activity_levels": [
            ("久坐不动", "几乎不运动，长时间坐着工作"),
            ("轻度活动", "每周运动 1-2 次"),
            ("中度活动", "每周运动 3-4 次"),
            ("高度活跃", "每周运动 5-6 次"),
            ("极度活跃", "每天高强度运动或体力劳动"),
        ],
        "goals": [
            ("减脂", "减少体脂，保持肌肉"),
            ("增肌", "增加肌肉量"),
            ("维持", "保持当前体型"),
        ],
        "intensities": ["温和", "标准", "激进"],
    })
    response = HTMLResponse(content=html)
    response.set_cookie(
        key="csrf_token", value=csrf_token,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, max_age=86400,
    )
    return response


# ── 保存 ─────────────────────────────────────────────────

@router.post("")
async def body_info_save(
    request: Request,
    height: str = Form(""),
    weight: str = Form(""),
    age: str = Form(""),
    gender: str = Form("男"),
    occupation: str = Form(""),
    activity_level: str = Form("久坐不动"),
    goal: str = Form("减脂"),
    intensity_level: str = Form("标准"),
    dietary_prefs: str = Form(""),
    csrf_token: str = Form(...),
):
    """保存身体信息"""
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login")

    # CSRF
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return _redirect_error("安全校验失败，请刷新页面重试")

    # 校验
    errors = validate_body_info(height, weight, age, gender, goal, intensity_level)
    if errors:
        return _redirect_error(errors[0])

    from server.db_adapter import get_db_adapter, save_body_info
    db = get_db_adapter()

    try:
        h = float(height)
        w = float(weight)
        a = int(age)
    except (ValueError, TypeError):
        return _redirect_error("输入数据格式错误")

    save_body_info(
        db,
        user_id=user["id"],
        height=h,
        weight=w,
        age=a,
        gender=gender,
        occupation=occupation.strip(),
        activity_level=activity_level,
        goal=goal,
        deficit_level=intensity_level,
        intensity_level=intensity_level,
        dietary_prefs=dietary_prefs.strip(),
    )

    # ── 修改身体信息后：用新数据自动重新生成「基础训练 + 基础饮食」计划 ──
    # 之后由用户在训练页 / 饮食页各自决定是否「反馈让 AI 重新生成」。
    from server.db_adapter import get_all_exercises, save_plan, get_body_info as _get_body_info
    from engine.plan_generator import PlanGenerator

    fresh = _get_body_info(db, user["id"])
    body_dict = {
        "height": fresh["height"],
        "weight": fresh["weight"],
        "age": fresh["age"],
        "gender": fresh["gender"],
        "occupation": fresh.get("occupation", ""),
        "activity_level": fresh["activity_level"],
        "deficit_level": fresh.get("deficit_level") or fresh.get("intensity_level") or "标准",
        "goal": fresh["goal"],
        "intensity_level": fresh.get("intensity_level") or fresh.get("deficit_level") or "标准",
    }
    # 基础训练计划（规则引擎，离线）
    try:
        gen = PlanGenerator()
        gen.set_exercise_library(get_all_exercises(db, user["id"]))
        plan_data = gen.generate_weekly_plan(body_dict, None)
        plan_data["confirmed"] = False
        save_plan(db, user["id"], plan_data)
    except Exception:
        pass
    # 基础饮食计划（规则引擎，离线）
    try:
        from server.routers.diet import _generate_diet_sync
        _generate_diet_sync(user["id"], fresh)
    except Exception:
        pass

    from urllib.parse import urlencode
    return RedirectResponse(
        url=f"/plan?{urlencode({'message': '已根据新身体信息生成基础训练与饮食计划，可在各页反馈让 AI 微调'})}",
        status_code=303,
    )


def _redirect_error(message: str) -> RedirectResponse:
    from urllib.parse import urlencode
    return RedirectResponse(
        url=f"/body?{urlencode({'error': message})}",
        status_code=303
    )


# ── 计算 BMR / TDEE / BMI ─────────────────────────────────

def _calc_stats(height_cm: float, weight_kg: float, age: int, gender: str,
                activity_level: str) -> dict:
    """根据身体信息计算 BMR、TDEE、BMI"""
    height_m = height_cm / 100
    bmi = round(weight_kg / (height_m * height_m), 1)

    # Mifflin-St Jeor 公式
    if gender == "女":
        bmr = round(9.6 * weight_kg + 1.8 * height_cm - 4.7 * age - 161, 1)
    else:
        bmr = round(10 * weight_kg + 6.25 * height_cm - 5 * age + 5, 1)

    # 活动系数
    activity_factors = {
        "久坐不动": 1.2,
        "轻度活动": 1.375,
        "中度活动": 1.55,
        "高度活跃": 1.725,
        "极度活跃": 1.9,
    }
    factor = activity_factors.get(activity_level, 1.2)
    tdee = round(bmr * factor)

    return {"bmi": bmi, "bmr": bmr, "tdee": tdee}


# ── JSON 保存身体信息（SPA 用）──────────────────────────────

@router.post("/api/save")
async def json_body_save(request: Request):
    """JSON 接口保存身体信息，返回体测结果"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    import json
    try:
        body = await request.json()
    except Exception:
        body = {}

    height = str(body.get("height", ""))
    weight = str(body.get("weight", ""))
    age = str(body.get("age", ""))
    gender = body.get("gender", "男")
    occupation = body.get("occupation", "")
    activity_level = body.get("activityLevel") or body.get("activity_level", "久坐不动")
    goal = body.get("goal", "减脂")
    intensity_level = body.get("intensityLevel") or body.get("intensity_level", "标准")
    dietary_prefs = body.get("dietaryPrefs") or body.get("dietary_prefs", "")

    errors = validate_body_info(height, weight, age, gender, goal, intensity_level)
    if errors:
        return JSONResponse({"error": errors[0]}, status_code=400)

    from server.db_adapter import get_db_adapter, save_body_info
    db = get_db_adapter()

    try:
        h = float(height)
        w = float(weight)
        a = int(age)
    except (ValueError, TypeError):
        return JSONResponse({"error": "输入数据格式错误"}, status_code=400)

    save_body_info(
        db,
        user_id=user["id"],
        height=h, weight=w, age=a, gender=gender,
        occupation=occupation.strip(),
        activity_level=activity_level,
        goal=goal,
        deficit_level=intensity_level,
        intensity_level=intensity_level,
        dietary_prefs=dietary_prefs.strip(),
    )

    # 自动生成基础训练计划
    from server.db_adapter import get_all_exercises, save_plan, get_body_info as _get_body_info
    from engine.plan_generator import PlanGenerator

    fresh = _get_body_info(db, user["id"])
    if fresh:
        body_dict = {
            "height": fresh["height"],
            "weight": fresh["weight"],
            "age": fresh["age"],
            "gender": fresh["gender"],
            "occupation": fresh.get("occupation", ""),
            "activity_level": fresh["activity_level"],
            "deficit_level": fresh.get("deficit_level") or "标准",
            "goal": fresh["goal"],
            "intensity_level": fresh.get("intensity_level") or "标准",
        }
        try:
            gen = PlanGenerator()
            gen.set_exercise_library(get_all_exercises(db, user["id"]))
            plan_data = gen.generate_weekly_plan(body_dict, None)
            plan_data["confirmed"] = False
            save_plan(db, user["id"], plan_data)
        except Exception:
            pass

    stats = _calc_stats(h, w, a, gender, activity_level)
    return JSONResponse({
        "success": True,
        "message": "身体信息已保存",
        **stats,
    })


# ── 获取身体信息 + 体测结果（SPA 用）────────────────────────

@router.get("/api/info")
async def json_body_info(request: Request):
    """JSON 接口获取身体信息和体测结果"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    from server.db_adapter import get_db_adapter, get_body_info as _get_body_info
    db = get_db_adapter()
    info = _get_body_info(db, user["id"])

    if not info:
        return JSONResponse({
            "has_info": False,
            "message": "尚未填写身体信息",
        })

    stats = _calc_stats(
        info["height"], info["weight"], info["age"],
        info["gender"], info["activity_level"] or "久坐不动",
    )

    return JSONResponse({
        "has_info": True,
        "height": info["height"],
        "weight": info["weight"],
        "age": info["age"],
        "gender": info["gender"],
        "occupation": info.get("occupation", ""),
        "activity_level": info["activity_level"] or "久坐不动",
        "goal": info["goal"] or "减脂",
        "intensity_level": info.get("intensity_level") or "标准",
        "dietary_prefs": info.get("dietary_prefs", ""),
        **stats,
    })
