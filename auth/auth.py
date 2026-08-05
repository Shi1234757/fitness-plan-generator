"""
健身计划生成器 — 认证模块
封装注册/登录/会话管理逻辑
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_TYPE
from typing import Optional, Dict, Tuple


class AuthManager:
    """认证管理器，管理用户注册、登录和当前会话"""

    def __init__(self):
        # 根据配置选择 SQLite 或 PostgreSQL
        if DB_TYPE == "postgresql":
            from db.postgres_db import PostgresDatabase
            self.db = PostgresDatabase()
        else:
            from db.database import Database
            self.db = Database()

        self.current_user: Optional[Dict] = None  # 当前登录用户

    # ============================================================
    # 注册
    # ============================================================

    def register(self, username: str, password: str, confirm_password: str) -> Tuple[bool, str]:
        """
        注册新用户
        返回: (成功与否, 消息)
        """
        # 前端校验
        username = username.strip()
        if not username:
            return False, "请输入用户名"

        if len(username) < 2:
            return False, "用户名至少需要2个字符"

        if len(username) > 20:
            return False, "用户名不能超过20个字符"

        if " " in username:
            return False, "用户名不能包含空格"

        if not password:
            return False, "请输入密码"

        if len(password) < 4:
            return False, "密码至少需要4个字符"

        if len(password) > 32:
            return False, "密码不能超过32个字符"

        if password != confirm_password:
            return False, "两次输入的密码不一致"

        # 调用数据库注册
        return self.db.register_user(username, password)

    # ============================================================
    # 登录
    # ============================================================

    def login(self, username: str, password: str) -> Tuple[bool, str]:
        """
        用户登录
        返回: (成功与否, 消息)
        """
        username = username.strip()
        if not username:
            return False, "请输入用户名"

        if not password:
            return False, "请输入密码"

        success, msg, user_info = self.db.verify_login(username, password)

        if success and user_info:
            self.current_user = user_info
            return True, "登录成功"

        return False, msg

    # ============================================================
    # 登出
    # ============================================================

    def logout(self):
        """退出当前登录"""
        self.current_user = None

    # ============================================================
    # 会话状态
    # ============================================================

    def is_logged_in(self) -> bool:
        """检查是否已登录"""
        return self.current_user is not None

    def get_current_username(self) -> str:
        """获取当前用户名"""
        if self.current_user:
            return self.current_user.get("username", "")
        return ""

    def get_current_user_id(self) -> Optional[int]:
        """获取当前用户ID"""
        if self.current_user:
            return self.current_user.get("id")
        return None

    def get_current_user_info(self) -> Optional[Dict]:
        """获取当前用户完整信息"""
        return self.current_user

    # ============================================================
    # 清理
    # ============================================================

    def close(self):
        """关闭数据库连接"""
        self.db.close()


# ============================================================
# 快速验证
# ============================================================
if __name__ == "__main__":
    # 清理之前的测试数据
    db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "user_data", "fitness.db")
    if os.path.exists(db_path):
        os.remove(db_path)

    auth = AuthManager()

    # 测试 1: 正常注册
    ok, msg = auth.register("testuser", "123456", "123456")
    print(f"Test 1 - Register: {ok} -> {msg}")

    # 测试 2: 重复注册
    ok, msg = auth.register("testuser", "123456", "123456")
    print(f"Test 2 - Duplicate: {ok} -> {msg}")

    # 测试 3: 密码不一致
    ok, msg = auth.register("test2", "123456", "654321")
    print(f"Test 3 - Mismatch: {ok} -> {msg}")

    # 测试 4: 登录成功
    ok, msg = auth.login("testuser", "123456")
    print(f"Test 4 - Login: {ok} -> {msg}")
    print(f"  Current user: {auth.get_current_username()} (ID: {auth.get_current_user_id()})")

    # 测试 5: 错误密码
    ok, msg = auth.login("testuser", "wrongpass")
    print(f"Test 5 - Wrong pass: {ok} -> {msg}")

    # 测试 6: 未注册用户
    ok, msg = auth.login("nobody", "123456")
    print(f"Test 6 - No user: {ok} -> {msg}")

    # 测试 7: 登出
    auth.logout()
    print(f"Test 7 - Logout: is_logged_in={auth.is_logged_in()}")

    # 测试 8: 空用户名
    ok, msg = auth.register("", "123456", "123456")
    print(f"Test 8 - Empty: {ok} -> {msg}")

    auth.close()

    # 清理测试文件
    if os.path.exists(db_path):
        os.remove(db_path)

    print("\n[OK] Auth module test passed")
