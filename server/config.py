"""
服务端配置
从 .env 读取，未配置时使用合理默认值。
"""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

def _load_dotenv():
    """尝试加载 .env 文件，不覆盖已有环境变量"""
    try:
        from dotenv import load_dotenv
        env_path = BASE_DIR / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)
    except ImportError:
        pass

_load_dotenv()


# ── 数据库配置 ──────────────────────────────────────────

# 本地双击即用：默认 SQLite（无需安装数据库）。
# 如需使用 PostgreSQL，请在 .env 中设置 DB_TYPE=postgresql。
# 注意：PostgreSQL 模式需要 db/postgres_db.py 模块（当前仓库未包含），
# 本地使用请保持为 sqlite。
DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()

# PostgreSQL（默认）
PG_HOST = os.getenv("PG_HOST", "127.0.0.1")
PG_PORT = int(os.getenv("PG_PORT", "5432"))
PG_USER = os.getenv("PG_USER", "postgres")
PG_PASSWORD = os.getenv("PG_PASSWORD", "20050507")
PG_DATABASE = os.getenv("PG_DATABASE", "fitness_planner")

# SQLite fallback（仅紧急情况使用）
SQLITE_PATH = os.getenv("SQLITE_PATH", str(BASE_DIR / "user_data" / "fitness.db"))


# ── JWT 配置 ────────────────────────────────────────────

JWT_SECRET = os.getenv("JWT_SECRET") or secrets.token_urlsafe(32)
JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "1440")  # 默认 24 小时
)


# ── 服务器配置 ──────────────────────────────────────────

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))


# ── 密码规则 ────────────────────────────────────────────

MIN_USERNAME_LENGTH = 3
MAX_USERNAME_LENGTH = 20
MIN_PASSWORD_LENGTH = 6
# 密码必须同时包含字母和数字
PASSWORD_REQUIRE_LETTER = True
PASSWORD_REQUIRE_DIGIT = True
