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
            self._sqlite = Database()
            self._ensure_sqlite_schema()

    def _placeholder(self) -> str:
        """返回当前数据库的 SQL 占位符"""
        return "%s" if self._is_pg else "?"

    def _ensure_sqlite_schema(self):
        """确保 SQLite 有 users 表"""
        db = self._sqlite
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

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

    pw_hash = hash_password(plain_password)
    sql = "INSERT INTO users (username, password) VALUES (%s, %s)"
    if db.is_pg:
        sql += " RETURNING id"
    user_id = db.execute_insert(sql, (username, pw_hash))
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
