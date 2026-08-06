"""
数据库适配层
统一封装 Database (SQLite) 和 PostgresDatabase (PostgreSQL)。
对上层暴露统一接口：fetchone / execute / execute_insert。
"""
import hashlib
import sys
import os
import bcrypt
from typing import Optional, Dict, Any

# 解决 Windows + PostgreSQL 编码问题
os.environ.setdefault("PGCLIENTENCODING", "UTF8")

# 确保项目根目录在 sys.path 中
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class DBAdapter:
    """统一数据库适配器。"""

    def __init__(self, use_postgres: bool = False):
        self._pg = None
        self._sqlite = None
        self._is_pg = use_postgres

        if use_postgres:
            from server.config import PG_HOST, PG_PORT, PG_USER, PG_PASSWORD, PG_DATABASE
            from db.postgres_db import PostgresDatabase
            self._pg = PostgresDatabase(
                host=PG_HOST, port=PG_PORT,
                user=PG_USER, password=PG_PASSWORD,
                dbname=PG_DATABASE,
            )
        else:
            from db.database import Database
            # Database.__init__ 已自动建好所有表（users/body_info/plans/...），
            # 无需再单独建表。
            self._sqlite = Database()

    def _placeholder(self) -> str:
        """返回当前数据库的 SQL 占位符"""
        return "%s" if self._is_pg else "?"

    # ── 统一查询方法 ──────────────────────────────────

    def fetchone(self, sql: str, params=None):
        """返回单行字典，无结果返回 None"""
        if self._is_pg:
            import psycopg2.extras
            cursor = self._pg.conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor
            )
            cursor.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row else None
        else:
            cursor = self._sqlite.conn.cursor()
            # SQLite 用 ? 替换 %s
            sqlite_sql = sql.replace("%s", "?") if "%s" in sql else sql
            cursor.execute(sqlite_sql, params or ())
            row = cursor.fetchone()
            if row is None:
                return None
            return {key: row[key] for key in row.keys()}

    def fetchall(self, sql: str, params=None):
        """返回多行字典列表，无结果返回空列表"""
        if self._is_pg:
            import psycopg2.extras
            cursor = self._pg.conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor
            )
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [dict(r) for r in rows] if rows else []
        else:
            cursor = self._sqlite.conn.cursor()
            sqlite_sql = sql.replace("%s", "?") if "%s" in sql else sql
            cursor.execute(sqlite_sql, params or ())
            rows = cursor.fetchall()
            if not rows:
                return []
            return [{key: r[key] for key in r.keys()} for r in rows]

    def execute(self, sql: str, params=None):
        """执行写操作（INSERT/UPDATE/DELETE），无返回值"""
        if self._is_pg:
            cursor = self._pg.conn.cursor()
            cursor.execute(sql, params)
            self._pg.conn.commit()
        else:
            sqlite_sql = sql.replace("%s", "?") if "%s" in sql else sql
            cursor = self._sqlite.conn.cursor()
            cursor.execute(sqlite_sql, params or ())
            self._sqlite.conn.commit()

    def execute_insert(self, sql: str, params=None) -> int:
        """执行 INSERT，返回新记录的 id"""
        if self._is_pg:
            cursor = self._pg.conn.cursor()
            cursor.execute(sql, params)
            row = cursor.fetchone()
            self._pg.conn.commit()
            return row[0] if row else 0
        else:
            sqlite_sql = sql.replace("%s", "?") if "%s" in sql else sql
            cursor = self._sqlite.conn.cursor()
            cursor.execute(sqlite_sql, params or ())
            self._sqlite.conn.commit()
            return cursor.lastrowid

    @property
    def is_pg(self) -> bool:
        return self._is_pg


# ── 全局实例（懒加载）──────────────────────────────────

_db: Optional[DBAdapter] = None


def get_db_adapter() -> DBAdapter:
    global _db
    if _db is None:
        from server.config import DB_TYPE
        use_pg = DB_TYPE != "sqlite"
        _db = DBAdapter(use_postgres=use_pg)
    return _db


# ── 密码工具（bcrypt + 旧 SHA-256 兼容）───────────────

def hash_password(password: str) -> str:
    """使用 bcrypt 哈希密码"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码。兼容旧版 SHA-256 + salt 哈希。"""
    # 先尝试 bcrypt（$2b$ 开头）
    if hashed_password.startswith("$2"):
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8"),
                hashed_password.encode("utf-8"),
            )
        except ValueError:
            return False

    # 检测旧版 SHA-256（64 位 hex）
    if len(hashed_password) == 64 and all(
        c in "0123456789abcdef" for c in hashed_password.lower()
    ):
        sha_input = f"{plain_password}fitness_app_salt_2025"
        expected = hashlib.sha256(sha_input.encode("utf-8")).hexdigest()
        return expected == hashed_password

    return False


# ── 用户操作 ───────────────────────────────────────────

def create_user(db: DBAdapter, username: str, plain_password: str) -> int:
    """创建用户，返回 user_id。用户名重复抛出 ValueError。"""
    username = username.strip()
    existing = db.fetchone(
        "SELECT id FROM users WHERE username = %s", (username,)
    )
    if existing:
        raise ValueError("用户名已存在")

    from datetime import datetime
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pw_hash = hash_password(plain_password)
    sql = "INSERT INTO users (username, password, created_at) VALUES (%s, %s, %s)"
    if db.is_pg:
        sql += " RETURNING id"
    user_id = db.execute_insert(sql, (username, pw_hash, now))
    return user_id


def authenticate_user(
    db: DBAdapter, username: str, plain_password: str
) -> Optional[Dict[str, Any]]:
    """验证用户名密码。成功返回用户字典，失败返回 None。
    旧版 SHA-256 密码首次验证成功后自动迁移为 bcrypt。"""
    user = db.fetchone(
        "SELECT id, username, password FROM users WHERE username = %s",
        (username,),
    )
    if not user:
        return None

    if verify_password(plain_password, user["password"]):
        pw = user["password"]
        # 旧密码自动迁移
        if len(pw) == 64 and all(
            c in "0123456789abcdef" for c in pw.lower()
        ):
            new_hash = hash_password(plain_password)
            db.execute(
                "UPDATE users SET password = %s WHERE id = %s",
                (new_hash, user["id"]),
            )
        return {"id": user["id"], "username": user["username"]}

    return None


def get_user_by_id(db: DBAdapter, user_id: int) -> Optional[Dict[str, Any]]:
    return db.fetchone(
        "SELECT id, username, created_at FROM users WHERE id = %s",
        (user_id,),
    )


# ── 身体信息操作 ────────────────────────────────────────

class Row(dict):
    """dict 子类：同时支持字典访问 row['col'] 与属性访问 row.col。
    因 fetchone 使用 RealDictCursor 返回 dict 子类，模板/代码用 row.col
    访问会抛 AttributeError，故在此包装以支持两种访问方式。"""
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)


def get_body_info(db: DBAdapter, user_id: int) -> Optional[Dict[str, Any]]:
    """获取用户身体信息，无记录返回 None"""
    row = db.fetchone(
        "SELECT id, user_id, height, weight, age, gender, "
        "occupation, activity_level, deficit_level, goal, "
        "intensity_level, dietary_prefs "
        "FROM body_info WHERE user_id = %s",
        (user_id,),
    )
    return Row(row) if row else None


def save_body_info(
    db: DBAdapter,
    user_id: int,
    height: float, weight: float, age: int,
    gender: str, occupation: str,
    activity_level: str, goal: str,
    deficit_level: str, intensity_level: str,
    dietary_prefs: str = "",
):
    """保存或更新身体信息。已存在则 UPDATE，不存在则 INSERT。"""
    from datetime import datetime
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = get_body_info(db, user_id)
    if existing:
        db.execute(
            "UPDATE body_info SET "
            "height=%s, weight=%s, age=%s, gender=%s, "
            "occupation=%s, activity_level=%s, deficit_level=%s, "
            "goal=%s, intensity_level=%s, dietary_prefs=%s, "
            "updated_at=%s "
            "WHERE user_id=%s",
            (height, weight, age, gender, occupation,
             activity_level, deficit_level, goal, intensity_level,
             dietary_prefs, now, user_id),
        )
    else:
        db.execute(
            "INSERT INTO body_info "
            "(user_id, height, weight, age, gender, occupation, "
            "activity_level, deficit_level, goal, intensity_level, dietary_prefs, updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (user_id, height, weight, age, gender, occupation,
             activity_level, deficit_level, goal, intensity_level, dietary_prefs, now),
        )


# ── 训练计划操作 ────────────────────────────────────────

def save_plan(db: DBAdapter, user_id: int, plan_data: dict) -> int:
    """保存训练计划。已存在则 UPDATE，不存在则 INSERT。返回 plan_id"""
    import json
    from datetime import datetime
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    plan_json = json.dumps(plan_data, ensure_ascii=False)
    existing = db.fetchone(
        "SELECT id FROM plans WHERE user_id = %s", (user_id,),
    )
    if existing:
        db.execute(
            "UPDATE plans SET plan_data = %s, created_at = %s WHERE user_id = %s",
            (plan_json, now, user_id),
        )
        return existing["id"]
    else:
        db.execute(
            "INSERT INTO plans (user_id, plan_data, created_at) VALUES (%s, %s, %s)",
            (user_id, plan_json, now),
        )
        row = db.fetchone("SELECT id FROM plans WHERE user_id = %s", (user_id,))
        return row["id"] if row else 0


def get_plan(db: DBAdapter, user_id: int):
    """获取用户最新训练计划"""
    import json
    row = db.fetchone(
        "SELECT id, plan_data, created_at FROM plans WHERE user_id = %s",
        (user_id,),
    )
    if row and row.get("plan_data"):
        if isinstance(row["plan_data"], str):
            row["plan_data"] = json.loads(row["plan_data"])
    return row


# ── 饮食计划操作 ────────────────────────────────────────

def save_diet(db: DBAdapter, user_id: int, diet_data: dict) -> int:
    """保存或更新饮食计划。已存在则 UPDATE，不存在则 INSERT。返回 diet_id"""
    import json
    from datetime import datetime
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    diet_json = json.dumps(diet_data, ensure_ascii=False)
    existing = db.fetchone(
        "SELECT id FROM diets WHERE user_id = %s", (user_id,),
    )
    if existing:
        db.execute(
            "UPDATE diets SET diet_data = %s, created_at = %s WHERE user_id = %s",
            (diet_json, now, user_id),
        )
        return existing["id"]
    else:
        db.execute(
            "INSERT INTO diets (user_id, diet_data, created_at) VALUES (%s, %s, %s)",
            (user_id, diet_json, now),
        )
        row = db.fetchone("SELECT id FROM diets WHERE user_id = %s", (user_id,))
        return row["id"] if row else 0


def get_diet(db: DBAdapter, user_id: int):
    """获取用户最新饮食计划（diet_data 已反序列化为 dict）"""
    import json
    row = db.fetchone(
        "SELECT id, diet_data, created_at FROM diets WHERE user_id = %s",
        (user_id,),
    )
    if row and row.get("diet_data"):
        if isinstance(row["diet_data"], str):
            row["diet_data"] = json.loads(row["diet_data"])
    return row


# ── 打卡操作 ────────────────────────────────────────────

def toggle_checkin(db: DBAdapter, user_id: int, date_str: str, plan_id: int = None):
    """切换打卡状态。返回 (checked_in: bool, record_id: int)"""
    existing = db.fetchone(
        "SELECT id FROM workout_log WHERE user_id = %s AND completed_at = %s",
        (user_id, date_str),
    )
    if existing:
        db.execute("DELETE FROM workout_log WHERE id = %s", (existing["id"],))
        return False, None
    else:
        if plan_id:
            db.execute(
                "INSERT INTO workout_log (user_id, plan_id, completed_at) "
                "VALUES (%s, %s, %s)",
                (user_id, plan_id, date_str),
            )
        else:
            db.execute(
                "INSERT INTO workout_log (user_id, completed_at) "
                "VALUES (%s, %s)",
                (user_id, date_str),
            )
        return True, None


def toggle_diet_checkin(db: DBAdapter, user_id: int, date_str: str, diet_plan_id: int = None):
    """切换饮食打卡状态（按天整日，meal_key='day'）。返回 (checked_in, record_id)"""
    existing = db.fetchone(
        "SELECT id FROM diet_log WHERE user_id = %s AND date_str = %s AND meal_key = 'day'",
        (user_id, date_str),
    )
    if existing:
        db.execute("DELETE FROM diet_log WHERE id = %s", (existing["id"],))
        return False, None
    if diet_plan_id:
        db.execute(
            "INSERT INTO diet_log (user_id, diet_plan_id, date_str, meal_key, completed) "
            "VALUES (%s, %s, %s, 'day', 1)",
            (user_id, diet_plan_id, date_str),
        )
    else:
        db.execute(
            "INSERT INTO diet_log (user_id, date_str, meal_key, completed) "
            "VALUES (%s, %s, 'day', 1)",
            (user_id, date_str),
        )
    return True, None


def get_diet_checkin_streak(db: DBAdapter, user_id: int):
    """计算饮食连续打卡天数（按天整日，meal_key='day'）。返回 int"""
    from datetime import datetime, timedelta
    today = datetime.now().date()
    streak = 0
    for i in range(365):
        check_date = today - timedelta(days=i)
        row = db.fetchone(
            "SELECT 1 FROM diet_log WHERE user_id = %s AND date_str = %s AND meal_key = 'day' LIMIT 1",
            (user_id, check_date.isoformat()),
        )
        if row:
            streak += 1
        else:
            if i == 0:
                streak += 1
            else:
                break
    return streak


def get_checkin_dates(db: DBAdapter, user_id: int, start: str, end: str):
    """获取日期范围内的打卡日期"""
    rows = db.fetchall(
        "SELECT completed_at FROM workout_log "
        "WHERE user_id = %s AND completed_at >= %s AND completed_at <= %s",
        (user_id, start, end),
    )
    return [r["completed_at"] for r in rows] if rows else []


# ── 配置项读写（供 LLM 开关等使用）──────────────────────

def get_setting(db: DBAdapter, key: str, default: str = "") -> str:
    """读取 settings 表的配置项；不存在返回 default"""
    try:
        row = db.fetchone("SELECT value FROM settings WHERE key = %s", (key,))
        if row and row.get("value") is not None:
            return row["value"]
    except Exception:
        pass
    return default


def set_setting(db: DBAdapter, key: str, value: str) -> None:
    """写入或更新 settings 表的配置项"""
    try:
        existing = db.fetchone("SELECT 1 FROM settings WHERE key = %s", (key,))
        if existing:
            db.execute("UPDATE settings SET value = %s WHERE key = %s", (value, key))
        else:
            db.execute("INSERT INTO settings (key, value) VALUES (%s, %s)", (key, value))
    except Exception:
        pass


# ── 动作库读取（供生成计划注入与动作库页复用）──────────────

def get_all_exercises(db: DBAdapter, user_id: int = None) -> list:
    """读取动作库：内置动作(is_builtin=1) + 指定用户的自定义动作。

    返回字段满足 PlanGenerator.set_exercise_library 的期望：
    name / category / target_muscle / description / safety_tips / video_url。
    """
    try:
        if user_id is not None:
            rows = db.fetchall(
                "SELECT id, name, target_muscle, description, steps, safety_tips, "
                "category, video_url, is_builtin, user_id FROM exercises "
                "WHERE is_builtin = 1 OR user_id = %s ORDER BY id",
                (user_id,),
            )
        else:
            rows = db.fetchall(
                "SELECT id, name, target_muscle, description, steps, safety_tips, "
                "category, video_url, is_builtin, user_id FROM exercises "
                "WHERE is_builtin = 1 ORDER BY id"
            )
        return rows or []
    except Exception:
        return []


def _is_allowed_video_url(url: str) -> bool:
    """校验视频链接是否来自允许的平台；空链接视为合法。"""
    ALLOWED = {
        "douyin.com", "iesdouyin.com", "bilibili.com", "b23.tv",
        "kuaishou.com", "kuaishouapp.com",
    }
    url = (url or "").strip()
    if not url:
        return True
    try:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
        host = host.lower().lstrip("www.")
        return any(host == a or host.endswith(f".{a}") for a in ALLOWED)
    except Exception:
        return False


def add_user_exercise(db, user_id, name, target_muscle, description,
                      steps, safety_tips, category, video_url=""):
    """用户添加自定义动作（仅自定义，is_builtin=0）"""
    name = (name or "").strip()
    target_muscle = (target_muscle or "").strip()
    description = (description or "").strip()
    if not name or not target_muscle or not description:
        return False, "动作名称、目标肌群和描述不能为空"
    if not _is_allowed_video_url(video_url):
        return False, "教学视频仅支持抖音、哔哩哔哩、快手等国内平台链接"
        from datetime import datetime
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """INSERT INTO exercises
                   (name, target_muscle, description, steps, safety_tips, category, video_url, is_builtin, user_id, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s)""",
            (name, target_muscle, description, (steps or "").strip(),
             (safety_tips or "").strip(), (category or "力量").strip(),
             (video_url or "").strip(), user_id, now),
        )
    return True, "动作添加成功"


def delete_exercise(db, exercise_id, user_id):
    """删除用户自定义动作（仅允许删除自己的、非内置动作）"""
    db.execute(
        "DELETE FROM exercises WHERE id = %s AND user_id = %s AND is_builtin = 0",
        (exercise_id, user_id),
    )
    return True, "已删除"


# ── 模块级便捷函数（供 router 延迟导入使用）──────────────

def fetchone(db: DBAdapter, sql: str, params=None):
    """模块级 fetchone 便捷函数"""
    return db.fetchone(sql, params)


def fetchall(db: DBAdapter, sql: str, params=None):
    """模块级 fetchall 便捷函数"""
    return db.fetchall(sql, params)


def execute(db: DBAdapter, sql: str, params=None):
    """模块级 execute 便捷函数"""
    return db.execute(sql, params)


def get_checkin_streak(db: DBAdapter, user_id: int):
    """计算连续打卡天数（含今天）、累计次数、称号。返回 dict"""
    from datetime import datetime, timedelta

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

    row = db.fetchone(
        "SELECT COUNT(*) as cnt FROM workout_log WHERE user_id = %s",
        (user_id,),
    )
    total = row["cnt"] if row else 0

    # 称号映射
    if total == 0:
        title = "新手上路"
    elif streak >= 28:
        title = "钢铁意志"
    elif streak >= 21:
        title = "自律达人"
    elif streak >= 14:
        title = "坚持不懈"
    elif streak >= 7:
        title = "一周全勤"
    elif streak >= 3:
        title = "渐入佳境"
    else:
        title = "新手上路"

    return {"streak": streak, "total": total, "title": title}
