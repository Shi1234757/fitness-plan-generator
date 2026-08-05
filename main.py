"""
健身计划生成器 — 应用入口
整合登录、注册、主面板，管理页面切换
"""

import tkinter as tk
from tkinter import messagebox
import os
import sys
import ctypes

# 确保模块查找路径正确
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

# ============================================================
# Windows DPI 感知（启动即启用，解决高 DPI 模糊问题）
# ============================================================
def _enable_dpi_awareness():
    """启用 Windows DPI 感知，避免高分辨率屏幕下界面模糊/错位"""
    if sys.platform != "win32":
        return
    try:
        # 尝试 SetProcessDpiAwareness (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            # 回退方案 (Windows Vista/7)
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

_enable_dpi_awareness()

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

        # 响应式布局：绑定窗口大小变化
        self.root.bind("<Configure>", self._on_window_resize)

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

    def _on_window_resize(self, event):
        """窗口大小变化时通知主面板更新侧边栏宽度"""
        # 仅响应根窗口本身的尺寸变化（忽略子widget冒泡的Configure事件）
        if event.widget is not self.root:
            return
        if not self.main_view:
            return
        # 用 root 的真实宽度（最大化/全屏时也会正确获取）
        real_w = self.root.winfo_width()
        if real_w > 100:  # 忽略极小值（窗口初始化时的中间状态）
            self.main_view._on_resize(real_w)

    def _center_window(self):
        """将窗口居中到屏幕"""
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        # 使用当前窗口的真实尺寸
        cur_w = self.root.winfo_width()
        cur_h = self.root.winfo_height()
        if cur_w <= 1:
            cur_w = WINDOW_WIDTH
        if cur_h <= 1:
            cur_h = WINDOW_HEIGHT
        x = (screen_w - cur_w) // 2
        y = (screen_h - cur_h) // 2
        self.root.geometry(f"{cur_w}x{cur_h}+{x}+{y}")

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
        db = auth_manager.db

        # 隐藏登录/注册页面
        if self.login_view:
            self.login_view.hide()
        if self.register_view:
            self.register_view.hide()

        # 更新窗口标题
        self.root.title(f"{APP_NAME} - {username}")

        # 检查是否需要引导（新用户无身体信息才触发）
        if not db.is_onboarding_completed(auth_manager.current_user["id"]):
            bmi = db.get_body_info(auth_manager.current_user["id"])
            # 已有身体信息的用户自动标记为引导完成
            if bmi and bmi.get("height") and bmi.get("weight") and bmi.get("age"):
                db.set_onboarding_completed(auth_manager.current_user["id"])
                self._show_main()
            else:
                self._show_onboarding()
        else:
            self._show_main()

    def _show_onboarding(self):
        """显示新用户引导向导"""
        from views.onboarding_view import OnboardingView
        self.onboarding_view = OnboardingView(
            self.root, self.auth_manager.db, self.auth_manager,
            self._on_onboarding_complete,
        )
        self.onboarding_view.show()

    def _on_onboarding_complete(self):
        """引导完成回调"""
        self._show_main()

    def _show_main(self):
        """显示主面板"""
        from views.main_view import MainView
        self.main_view = MainView(
            self.root,
            self.auth_manager,
            on_logout=self._on_logout,
        )
        self.main_view.show()
        # 主动同步一次侧边栏宽度（处理全屏/最大化窗口的情况）
        self.root.update_idletasks()
        self.main_view._on_resize(self.root.winfo_width())

    def _on_logout(self):
        """退出登录"""
        if self.auth_manager:
            self.auth_manager.logout()
            self.auth_manager = None

        if self.main_view:
            self.main_view.hide()
            self.main_view = None

        self.root.title(f"{APP_NAME} v{APP_VERSION}")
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
