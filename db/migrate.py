"""
数据库迁移工具：将 SQLite 数据一键迁移到 PostgreSQL
使用方法：
    python -m db.migrate  — 使用默认配置迁移
"""

import os
import sys
import json
import sqlite3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DATA_DIR, DB_PATH
from db.database import Database as SQLiteDB
from db.postgres_db import PostgresDatabase


def migrate_sqlite_to_postgres(pg_host="localhost", pg_port=5432,
                                pg_user="postgres", pg_password="postgres",
                                pg_dbname="fitness_planner"):
    """将 SQLite 中的所有数据迁移到 PostgreSQL"""
    print("=" * 60)
    print("  SQLite → PostgreSQL 数据迁移工具")
    print("=" * 60)

    # 1. 连接 SQLite
    if not os.path.exists(DB_PATH):
        print(f"\n[错误] SQLite 数据库不存在: {DB_PATH}")
        print("请先使用 SQLite 模式运行程序录入数据后再执行迁移。")
        return False

    print(f"\n[1/5] 连接 SQLite: {DB_PATH}")
    sqlite_conn = sqlite3.connect(DB_PATH)
    sqlite_conn.row_factory = sqlite3.Row

    # 2. 连接 PostgreSQL
    print(f"[2/5] 连接 PostgreSQL: {pg_host}:{pg_port}/{pg_dbname}")
    try:
        pg = PostgresDatabase(
            host=pg_host, port=pg_port, user=pg_user,
            password=pg_password, dbname=pg_dbname
        )
    except Exception as e:
        print(f"[错误] 无法连接 PostgreSQL: {e}")
        print("请确认：")
        print("  1. PostgreSQL 服务正在运行")
        print(f"  2. 数据库 '{pg_dbname}' 已创建（CREATE DATABASE {pg_dbname};）")
        print("  3. 连接信息正确（host/port/user/password）")
        return False

    # 3. 迁移 users
    print("[3/5] 迁移用户数据...")
    sqlite_cursor = sqlite_conn.cursor()
    sqlite_cursor.execute("SELECT id, username, password, created_at FROM users")
    users = sqlite_cursor.fetchall()

    pg_cursor = pg.conn.cursor()
    for u in users:
        try:
            pg_cursor.execute(
                "INSERT INTO users (username, password, created_at) VALUES (%s, %s, %s) "
                "ON CONFLICT (username) DO NOTHING",
                (u["username"], u["password"], u["created_at"])
            )
        except Exception as e:
            print(f"  跳过用户 {u['username']}: {e}")
    pg.conn.commit()
    print(f"  已迁移 {len(users)} 个用户")

    # 获取用户名到新 ID 的映射
    pg_cursor.execute("SELECT id, username FROM users")
    user_id_map = {row[1]: row[0] for row in pg_cursor.fetchall()}

    # 4. 迁移 body_info
    print("[4/5] 迁移身体信息数据...")
    sqlite_cursor.execute("""
        SELECT bi.*, u.username FROM body_info bi
        JOIN users u ON bi.user_id = u.id
    """)
    body_rows = sqlite_cursor.fetchall()

    count = 0
    for r in body_rows:
        new_uid = user_id_map.get(r["username"])
        if not new_uid:
            continue
        try:
            pg_cursor.execute(
                "SELECT id FROM body_info WHERE user_id = %s", (new_uid,)
            )
            if pg_cursor.fetchone():
                continue  # 已存在
            pg_cursor.execute("""
                INSERT INTO body_info
                    (user_id, height, weight, age, gender, deficit_level,
                     goal, intensity_level, occupation, activity_level, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (new_uid, r["height"], r["weight"], r["age"], r["gender"],
                  r["deficit_level"], r["goal"], r["intensity_level"],
                  r["occupation"], r["activity_level"], r["updated_at"]))
            count += 1
        except Exception as e:
            print(f"  跳过用户 {r['username']} 身体信息: {e}")
    pg.conn.commit()
    print(f"  已迁移 {count} 条身体信息")

    # 5. 迁移 plans 和 diets
    print("[5/5] 迁移训练计划和饮食数据...")
    p_count, d_count = 0, 0

    sqlite_cursor.execute("""
        SELECT p.*, u.username FROM plans p JOIN users u ON p.user_id = u.id
    """)
    for r in sqlite_cursor.fetchall():
        new_uid = user_id_map.get(r["username"])
        if not new_uid:
            continue
        try:
            pg_cursor.execute(
                "INSERT INTO plans (user_id, plan_data, created_at) VALUES (%s, %s, %s)",
                (new_uid, r["plan_data"], r["created_at"])
            )
            p_count += 1
        except Exception:
            pass

    sqlite_cursor.execute("""
        SELECT d.*, u.username FROM diets d JOIN users u ON d.user_id = u.id
    """)
    for r in sqlite_cursor.fetchall():
        new_uid = user_id_map.get(r["username"])
        if not new_uid:
            continue
        try:
            pg_cursor.execute(
                "INSERT INTO diets (user_id, diet_data, created_at) VALUES (%s, %s, %s)",
                (new_uid, r["diet_data"], r["created_at"])
            )
            d_count += 1
        except Exception:
            pass

    pg.conn.commit()
    print(f"  已迁移 {p_count} 条训练计划, {d_count} 条饮食推荐")

    # 完成
    sqlite_conn.close()
    pg.close()
    print("\n" + "=" * 60)
    print("  迁移完成！")
    print("  请将 config.py 中的 DB_TYPE 改为 'postgresql' 即可切换数据库。")
    print("=" * 60)
    return True


if __name__ == "__main__":
    migrate_sqlite_to_postgres()
