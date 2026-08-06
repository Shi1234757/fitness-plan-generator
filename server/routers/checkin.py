"""
打卡路由：Toggle / Streak / Dates
"""
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Form
from fastapi.responses import JSONResponse

from server.dependencies import get_current_user
from server.csrf import verify_csrf

router = APIRouter(prefix="/api/checkin", tags=["checkin"])

# 打卡时间窗口
CHECKIN_START_HOUR = 6
CHECKIN_END_HOUR = 23

CHECKIN_MOTIVATIONS = [
    "每一次打卡都是对自己的承诺！",
    "坚持下去，你比想象中更强大！",
    "今天的汗水是明天的底气！",
    "自律即自由，你做到了！",
    "不要忽视每天的小进步！",
    "只管努力，剩下的交给时间！",
    "不积跬步，无以至千里！",
    "你今天的选择决定了明天的你！",
]


def _now():
    """当前时间"""
    from datetime import datetime as dt
    return dt.now().strftime("%Y-%m-%d %H:%M:%S")


@router.post("/toggle")
async def toggle_checkin(
    request: Request,
    date: str = Form(...),
    plan_id: str = Form(""),
    csrf_token: str = Form(...),
):
    """Toggle 某一天的打卡状态（允许取消当天、允许补打）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    try:
        verify_csrf(request, csrf_token)
    except Exception:
        return JSONResponse({"error": "安全校验失败"}, status_code=403)

    from server.db_adapter import get_db_adapter, fetchone as db_fetchone, execute as db_execute

    # 时间窗口检查（仅当天不在此窗口内拒绝）
    date_obj = datetime.strptime(date, "%Y-%m-%d").date()
    today = datetime.now().date()
    if date_obj == today:
        hour = datetime.now().hour
        if hour < CHECKIN_START_HOUR:
            return JSONResponse(
                {"error": f"打卡时间为 {CHECKIN_START_HOUR}:00-次日 {CHECKIN_END_HOUR}:00"},
                status_code=400,
            )

    db = get_db_adapter()
    pid = int(plan_id) if plan_id else None

    # 审核模式：未确认计划前不允许打卡（忠实还原原版 _toggle_checkin）
    from server.db_adapter import get_plan
    plan = get_plan(db, user["id"])
    if plan and plan.get("plan_data"):
        plan_data = plan["plan_data"]
        if isinstance(plan_data, str):
            import json as _json
            plan_data = _json.loads(plan_data)
        if not plan_data.get("confirmed"):
            return JSONResponse(
                {"error": "计划审核中，请先确认使用此训练计划后再开始打卡"},
                status_code=400,
            )

    # 检查是否已打卡
    existing = db_fetchone(db,
        "SELECT id, completed_at FROM workout_log "
        "WHERE user_id = %s AND completed_at = %s"
        + (" AND plan_id = %s" if pid else ""),
        (user["id"], date) + ((pid,) if pid else ()),
    )

    if existing:
        # 取消打卡（删除记录）
        db_execute(db, "DELETE FROM workout_log WHERE id = %s", (existing["id"],))
        return JSONResponse({
            "success": True,
            "action": "cancel",
            "message": "已取消打卡",
            "date": date,
        })
    else:
        # 打卡（插入记录）
        if pid:
            db_execute(db,
                "INSERT INTO workout_log (user_id, plan_id, completed_at) "
                "VALUES (%s, %s, %s)",
                (user["id"], pid, date),
            )
        else:
            db_execute(db,
                "INSERT INTO workout_log (user_id, completed_at) "
                "VALUES (%s, %s)",
                (user["id"], date),
            )

        # 获取连续打卡和累计次数
        streak = _get_streak(db, user["id"])
        total = _get_total(db, user["id"])

        # 随机激励文案
        import random
        motivation = random.choice(CHECKIN_MOTIVATIONS)

        # 称号
        if streak >= 30:
            title = "钢铁意志"
        elif streak >= 21:
            title = "习惯养成"
        elif streak >= 14:
            title = "两周坚持"
        elif streak >= 7:
            title = "一周全勤"
        elif streak >= 3:
            title = "自律达人"
        else:
            title = "渐入佳境"

        return JSONResponse({
            "success": True,
            "action": "checkin",
            "message": motivation,
            "date": date,
            "streak": streak,
            "total": total,
            "title": title,
        })


@router.get("/streak")
async def get_streak(request: Request):
    """获取连续打卡天数（含今天）"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    from server.db_adapter import get_db_adapter
    db = get_db_adapter()
    streak = _get_streak(db, user["id"])
    total = _get_total(db, user["id"])

    # 称号
    if streak >= 30:
        title = "钢铁意志"
    elif streak >= 21:
        title = "习惯养成"
    elif streak >= 14:
        title = "两周坚持"
    elif streak >= 7:
        title = "一周全勤"
    elif streak >= 3:
        title = "自律达人"
    else:
        title = "渐入佳境"

    return JSONResponse({
        "streak": streak,
        "total": total,
        "title": title,
    })


@router.get("/dates")
async def get_dates(request: Request, start: str = "", end: str = ""):
    """获取指定日期范围内的打卡日期"""
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"error": "未登录"}, status_code=401)

    from server.db_adapter import get_db_adapter, fetchall as db_fetchall

    db = get_db_adapter()
    rows = db_fetchall(db,
        "SELECT completed_at FROM workout_log "
        "WHERE user_id = %s AND completed_at >= %s AND completed_at <= %s "
        "ORDER BY completed_at",
        (user["id"], start, end),
    )
    return JSONResponse({
        "dates": [r["completed_at"] for r in rows if r["completed_at"]],
    })


# ── 辅助 ────────────────────────────────────────────────

def _get_streak(db, user_id: int) -> int:
    """计算连续打卡天数（往前倒推，含今天）"""
    from server.db_adapter import execute as db_execute

    today = datetime.now().date()
    streak = 0
    for i in range(365):
        check_date = today - timedelta(days=i)
        row = db.fetchone(
            "SELECT 1 FROM workout_log WHERE user_id = %s AND completed_at = %s LIMIT 1",
            (user_id, check_date.isoformat()),
        )
        if row:
            streak += 1
        else:
            if i == 0:
                streak += 1  # 今天未打卡，继续往前
            else:
                break
    return streak


def _get_total(db, user_id: int) -> int:
    """获取累计打卡总次数"""
    row = db.fetchone(
        "SELECT COUNT(*) as cnt FROM workout_log WHERE user_id = %s",
        (user_id,),
    )
    return row["cnt"] if row else 0
