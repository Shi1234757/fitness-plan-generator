"""动作库页面与增删自定义动作接口"""
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from server.dependencies import get_current_user
from server.csrf import verify_csrf, generate_csrf_token
from server.jinja_setup import jinja_env

router = APIRouter(prefix="/exercise", tags=["exercise"])
api_router = APIRouter(prefix="/api/exercise", tags=["exercise_api"])

CATEGORIES = ["力量", "有氧", "柔韧"]


@router.get("", response_class=HTMLResponse)
async def exercise_page(request: Request):
    user = await get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)

    from server.db_adapter import get_db_adapter, get_all_exercises
    db = get_db_adapter()
    exercises = get_all_exercises(db, user["id"])

    csrf_token = generate_csrf_token()
    html = jinja_env.get_template("exercise.html").render(
        request=request,
        user=user,
        exercises=exercises,
        categories=CATEGORIES,
        csrf_token=csrf_token,
    )
    resp = HTMLResponse(content=html)
    resp.set_cookie(key="csrf_token", value=csrf_token, httponly=False, samesite="lax")
    return resp


@api_router.post("/add")
async def api_exercise_add(
    request: Request,
    name: str = Form(""),
    target_muscle: str = Form(""),
    description: str = Form(""),
    steps: str = Form(""),
    safety_tips: str = Form(""),
    category: str = Form("力量"),
    video_url: str = Form(""),
    csrf_token: str = Form(...),
):
    user = await get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"ok": False, "msg": "未登录"})
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse(status_code=403, content={"ok": False, "msg": "CSRF 校验失败"})

    from server.db_adapter import get_db_adapter, add_user_exercise
    db = get_db_adapter()
    ok, msg = add_user_exercise(
        db, user["id"], name, target_muscle, description,
        steps, safety_tips, category, video_url,
    )
    if not ok:
        return JSONResponse(status_code=400, content={"ok": False, "msg": msg})
    return JSONResponse(content={"ok": True, "msg": msg})


@api_router.post("/delete")
async def api_exercise_delete(
    request: Request,
    exercise_id: int = Form(...),
    csrf_token: str = Form(...),
):
    user = await get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"ok": False, "msg": "未登录"})
    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse(status_code=403, content={"ok": False, "msg": "CSRF 校验失败"})

    from server.db_adapter import get_db_adapter, delete_exercise
    db = get_db_adapter()
    delete_exercise(db, exercise_id, user["id"])
    return JSONResponse(content={"ok": True, "msg": "已删除"})
