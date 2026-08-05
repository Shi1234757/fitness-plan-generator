"""
健身计划生成器 — 完整主面板
左侧黑金导航栏 + 右侧内容区，支持5个功能页面切换
"""

import tkinter as tk
from tkinter import ttk
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    Colors, Fonts, SIDEBAR_WIDTH,
    PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL,
    APP_NAME,
)
from views.body_info_view import BodyInfoView
from views.plan_view import PlanView
from views.diet_view import DietView
from views.exercise_view import ExerciseView
from views.history_view import HistoryView
from views.settings_view import SettingsView


class MainView:
    """完整主面板：侧边栏 + 内容区"""

    # 导航项目定义
    NAV_ITEMS = [
        {"key": "body", "label": "身体信息", "icon": "📋"},
        {"key": "plan", "label": "训练计划", "icon": "💪"},
        {"key": "diet", "label": "饮食推荐", "icon": "🍽"},
        {"key": "exercise", "label": "动作库", "icon": "📖"},
        {"key": "history", "label": "历史记录", "icon": "📂"},
        {"key": "settings", "label": "设置", "icon": "⚙️"},
    ]

    def __init__(self, parent: tk.Tk, auth_manager, on_logout):
        self.parent = parent
        self.auth = auth_manager
        self.db = auth_manager.db
        self.user = auth_manager.current_user
        self.on_logout = on_logout
        self.current_page = None
        self._sidebar_width = SIDEBAR_WIDTH

        # 主容器
        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_sidebar()
        self._build_content()
        self._init_pages()

    # ============================================================
    # 侧边栏
    # ============================================================

    def _build_sidebar(self):
        """构建左侧导航栏"""
        self.sidebar = tk.Frame(
            self.frame,
            bg=Colors.BG_SIDEBAR,
            width=self._sidebar_width,
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Logo 区域
        logo_frame = tk.Frame(self.sidebar, bg=Colors.BG_SIDEBAR, height=70)
        logo_frame.pack(fill="x")
        logo_frame.pack_propagate(False)

        tk.Label(
            logo_frame,
            text="FITNESS",
            font=("Microsoft YaHei", 20, "bold"),
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SIDEBAR,
        ).pack(pady=(15, 0))

        # 分割线
        tk.Frame(
            self.sidebar,
            bg=Colors.BORDER,
            height=1,
        ).pack(fill="x", padx=20, pady=(10, 5))

        # 导航按钮容器
        self.nav_frame = tk.Frame(self.sidebar, bg=Colors.BG_SIDEBAR)
        self.nav_frame.pack(fill="both", expand=True, padx=0, pady=5)

        self.nav_buttons = {}
        for item in self.NAV_ITEMS:
            btn = tk.Button(
                self.nav_frame,
                text=item['label'],
                font=Fonts.BODY,
                fg=Colors.TEXT_SECONDARY,
                bg=Colors.BG_SIDEBAR,
                activeforeground=Colors.GOLD_PRIMARY,
                activebackground=Colors.BG_TERTIARY,
                relief="flat",
                anchor="w",
                cursor="hand2",
                padx=25,
                pady=10,
                bd=0,
                highlightthickness=0,
                command=lambda k=item["key"]: self._switch_page(k),
            )
            btn.pack(fill="x")
            self.nav_buttons[item["key"]] = btn

        # 底部：用户信息 + 退出
        bottom_frame = tk.Frame(self.sidebar, bg=Colors.BG_SIDEBAR)
        bottom_frame.pack(side="bottom", fill="x", pady=10)

        # 分割线
        tk.Frame(
            bottom_frame,
            bg=Colors.BORDER,
            height=1,
        ).pack(fill="x", padx=20, pady=(0, 10))

        # 用户名
        username = self.auth.get_current_username()
        self.user_label = tk.Label(
            bottom_frame,
            text=f"  {username}",
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SIDEBAR,
            anchor="w",
        )
        self.user_label.pack(fill="x", padx=10)

        # 退出按钮
        logout_btn = tk.Button(
            bottom_frame,
            text="  退出登录",
            font=Fonts.SMALL,
            fg=Colors.TEXT_DISABLED,
            bg=Colors.BG_SIDEBAR,
            activeforeground=Colors.ERROR,
            activebackground=Colors.BG_SIDEBAR,
            relief="flat",
            anchor="w",
            cursor="hand2",
            padx=10,
            pady=6,
            bd=0,
            command=self._handle_logout,
        )
        logout_btn.pack(fill="x", pady=(2, 0))

    def _on_resize(self, new_window_width):
        """窗口大小变化时动态调整侧边栏宽度"""
        new_sidebar_w = max(180, min(220, int(new_window_width * 0.17)))
        if new_sidebar_w != self._sidebar_width:
            self._sidebar_width = new_sidebar_w
            self.sidebar.configure(width=new_sidebar_w)

    # ============================================================
    # 内容区域
    # ============================================================

    def _build_content(self):
        """构建右侧内容区（含滚动支持）"""
        self.content_area = tk.Frame(self.frame, bg=Colors.BG_MAIN)
        self.content_area.pack(side="left", fill="both", expand=True)

        # 顶部标题栏
        self.title_bar = tk.Frame(self.content_area, bg=Colors.BG_MAIN, height=50)
        self.title_bar.pack(fill="x")

        self.page_title = tk.Label(
            self.title_bar,
            text="",
            font=Fonts.TITLE_PAGE,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_MAIN,
            anchor="w",
        )
        self.page_title.pack(side="left", padx=25, pady=(10, 0))

        # 分割线
        tk.Frame(
            self.content_area,
            bg=Colors.BORDER,
            height=1,
        ).pack(fill="x", padx=20)

        # 页面容器：每个子页面自己负责内部滚动
        self.page_container = tk.Frame(self.content_area, bg=Colors.BG_MAIN)
        self.page_container.pack(fill="both", expand=True)

    # ============================================================
    # 子页面初始化
    # ============================================================

    def _init_pages(self):
        """初始化所有子页面（延迟加载）"""
        self.pages = {}

    def _get_or_create_page(self, key):
        """获取或创建子页面"""
        if key in self.pages:
            return self.pages[key]

        inner = self.page_container

        if key == "body":
            page = BodyInfoView(
                inner,
                self.db,
                self.user,
                self._on_body_info_saved,
            )
        elif key == "plan":
            page = PlanView(inner, self.auth)
            page.set_main_view(self)
        elif key == "diet":
            page = DietView(inner, self.auth)
            page.set_main_view(self)
        elif key == "exercise":
            page = ExerciseView(inner, self.auth)
        elif key == "history":
            page = HistoryView(inner, self.auth)
        elif key == "settings":
            page = SettingsView(inner, self.auth)
        else:
            return None

        self.pages[key] = page

        # 双向关联 PlanView 和 DietView，实现联动生成
        self._wire_plan_diet()

        return page

    def _wire_plan_diet(self):
        """将 PlanView 和 DietView 互相绑定，实现训练计划与饮食推荐的联动生成"""
        if "plan" in self.pages and "diet" in self.pages:
            self.pages["plan"].set_diet_view(self.pages["diet"])
            self.pages["diet"].set_plan_view(self.pages["plan"])

    # ============================================================
    # 页面切换
    # ============================================================

    def _switch_page(self, key):
        """切换到指定页面"""
        # 隐藏当前页面
        if self.current_page and self.current_page in self.pages:
            self.pages[self.current_page].hide()

        # 更新导航按钮高亮
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.config(
                    fg=Colors.GOLD_PRIMARY,
                    bg=Colors.BG_TERTIARY,
                )
            else:
                btn.config(
                    fg=Colors.TEXT_SECONDARY,
                    bg=Colors.BG_SIDEBAR,
                )

        # 获取/创建新页面
        page = self._get_or_create_page(key)
        if page:
            page.show()
            self.current_page = key

            # 更新标题
            title_map = {item["key"]: item["label"] for item in self.NAV_ITEMS}
            self.page_title.config(text=f"  {title_map.get(key, '')}")

    # ============================================================
    # 退出登录
    # ============================================================

    def _handle_logout(self):
        """退出登录"""
        self.on_logout()

    def _on_body_info_saved(self):
        """身体信息保存成功后，刷新当前用户信息 + 检查是否有待触发的新周期/新周"""
        self.user = self.auth.current_user

        # 如果训练计划页有待触发的新周期（从 28 天全完成弹窗来的）
        if "plan" in self.pages and getattr(self.pages["plan"], "_pending_new_cycle", False):
            self.pages["plan"]._pending_new_cycle = False
            self.frame.after(300, self.pages["plan"]._start_new_cycle)
            self._switch_page("plan")
            return

        # 如果饮食计划页有待触发的新周（从 7 天全完成弹窗来的）
        if "diet" in self.pages and getattr(self.pages["diet"], "_pending_new_week", False):
            self.pages["diet"]._pending_new_week = False
            self.frame.after(300, self.pages["diet"]._start_new_week)
            self._switch_page("diet")
            return

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        """显示主面板，默认打开身体信息页"""
        self.frame.pack(fill="both", expand=True)
        # 强制同步一次侧边栏宽度（适配最大化/全屏状态）
        self.frame.update_idletasks()
        self._on_resize(self.frame.winfo_width())
        self._switch_page("body")

    def hide(self):
        """隐藏主面板"""
        self.frame.pack_forget()
