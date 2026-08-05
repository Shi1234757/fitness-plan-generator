"""
健身计划生成器 — 应用入口
整合登录、注册、主面板，管理页面切换
"""

import tkinter as tk
from tkinter import messagebox
import os
import sys

# 确保模块查找路径正确
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from config import (
    APP_NAME, APP_VERSION,
    WINDOW_WIDTH, WINDOW_HEIGHT, WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT,
    Colors,
)
from views.login_view import LoginView
from views.register_view import RegisterView


class App:
    """主应用程序"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.root.minsize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)
        self.root.configure(bg=Colors.BG_MAIN)

        # 关闭确认
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # 窗口居中
        self._center_window()

        # 禁止最大化（可选，保持设计尺寸）
        # self.root.resizable(True, True)

        # 页面实例（延迟注册，先定义顺序）
        self.login_view = None
        self.register_view = None
        self.main_view = None

        # 共享 AuthManager
        self.auth_manager = None

        # 初始化，显示登录页
        self._show_login()

    def _on_close(self):
        """关闭窗口确认"""
        if messagebox.askyesno("退出确认", "确定要退出健身计划生成器吗？"):
            self.root.destroy()

    def _center_window(self):
        """将窗口居中到屏幕"""
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w - WINDOW_WIDTH) // 2
        y = (screen_h - WINDOW_HEIGHT) // 2
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{x}+{y}")

    # ============================================================
    # 页面切换
    # ============================================================

    def _show_login(self):
        """显示登录页面"""
        if self.login_view is None:
            self.login_view = LoginView(
                self.root,
                on_login_success=self._on_login_success,
                on_goto_register=self._show_register,
            )
        self.login_view.show()

    def _show_register(self):
        """显示注册页面"""
        if self.register_view is None:
            self.register_view = RegisterView(
                self.root,
                on_register_success=self._on_login_success,
                on_goto_login=self._show_login,
            )
        self.register_view.show()

    def _on_login_success(self, auth_manager):
        """登录成功后的处理"""
        self.auth_manager = auth_manager
        username = auth_manager.get_current_username()

        # 隐藏登录/注册页面
        if self.login_view:
            self.login_view.hide()
        if self.register_view:
            self.register_view.hide()

        # 更新窗口标题
        self.root.title(f"{APP_NAME} - {username}")

        # 显示主面板（阶段三实现）
        self._show_main()

    def _show_main(self):
        """显示主面板（占位，阶段三完善）"""
        # 临时主面板，后续替换为完整 MainView
        from views.main_view import MainView
        self.main_view = MainView(
            self.root,
            self.auth_manager,
            on_logout=self._on_logout,
        )
        self.main_view.show()

    def _on_logout(self):
        """退出登录"""
        if self.auth_manager:
            self.auth_manager.logout()
            self.auth_manager = None

        if self.main_view:
            self.main_view.hide()
            self.main_view = None

        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self._center_window()
        self._show_login()

    def run(self):
        """启动应用"""
        self.root.mainloop()


# ============================================================
# 入口
# ============================================================
if __name__ == "__main__":
    app = App()
    app.run()
