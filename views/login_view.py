"""
健身计划生成器 — 登录页面
黑金主题登录界面
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL, CORNER_RADIUS
from auth.auth import AuthManager


class LoginView:
    """登录页面"""

    def __init__(self, parent: tk.Tk, on_login_success, on_goto_register):
        """
        parent: 根窗口
        on_login_success: 登录成功回调
        on_goto_register: 切换到注册页回调
        """
        self.parent = parent
        self.on_login_success = on_login_success
        self.on_goto_register = on_goto_register
        self.auth = AuthManager()

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def _build_ui(self):
        """构建登录界面"""

        # 居中容器
        card_width = 420
        card = tk.Frame(
            self.frame,
            bg=Colors.BG_SECONDARY,
            width=card_width,
            highlightthickness=0,
        )
        card.place(relx=0.5, rely=0.5, anchor="center", width=card_width)

        # 顶部间距
        tk.Frame(card, bg=Colors.BG_SECONDARY, height=30).pack()

        # Logo 标题
        title_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        title_frame.pack(fill="x", padx=PADDING_LARGE)

        tk.Label(
            title_frame,
            text="FITNESS",
            font=("Microsoft YaHei", 28, "bold"),
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
        ).pack()

        tk.Label(
            title_frame,
            text="健身计划生成器",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
        ).pack(pady=(0, 5))

        # 分割线
        sep = tk.Frame(card, bg=Colors.GOLD_PRIMARY, height=2, width=60)
        sep.pack(pady=(0, 15))

        # 用户名输入
        tk.Label(
            card,
            text="用户名",
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SECONDARY,
            anchor="w",
        ).pack(fill="x", padx=PADDING_LARGE, pady=(0, 4))

        self.username_entry = tk.Entry(
            card,
            font=Fonts.BODY,
            bg=Colors.BG_TERTIARY,
            fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=Colors.BORDER,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        self.username_entry.pack(fill="x", padx=PADDING_LARGE, ipady=8)

        # 密码输入
        tk.Label(
            card,
            text="密码",
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SECONDARY,
            anchor="w",
        ).pack(fill="x", padx=PADDING_LARGE, pady=(12, 4))

        # 密码行容器（输入框 + 显示/隐藏切换）
        pwd_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        pwd_frame.pack(fill="x", padx=PADDING_LARGE)

        self.password_entry = tk.Entry(
            pwd_frame,
            font=Fonts.BODY,
            bg=Colors.BG_TERTIARY,
            fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat",
            bd=0,
            show="*",
            highlightthickness=1,
            highlightbackground=Colors.BORDER,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        self.password_entry.pack(side="left", fill="x", expand=True, ipady=8)

        self._pwd_visible = False
        self.pwd_toggle_btn = tk.Label(
            pwd_frame,
            text="◉",
            font=("Segoe UI Symbol", 14),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_TERTIARY,
            cursor="hand2",
            width=2,
        )
        self.pwd_toggle_btn.pack(side="left", ipady=7, padx=(0, 0))
        self.pwd_toggle_btn.bind("<Button-1>", lambda e: self._toggle_password_visibility())

        # 错误提示
        self.error_label = tk.Label(
            card,
            text="",
            font=Fonts.SMALL,
            fg=Colors.ERROR,
            bg=Colors.BG_SECONDARY,
        )
        self.error_label.pack(fill="x", padx=PADDING_LARGE, pady=(8, 0))

        # 登录按钮
        self.login_btn = tk.Button(
            card,
            text="登 录",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN,
            bg=Colors.GOLD_PRIMARY,
            activeforeground=Colors.BG_MAIN,
            activebackground=Colors.GOLD_ACTIVE,
            relief="flat",
            cursor="hand2",
            command=self._handle_login,
        )
        self.login_btn.pack(fill="x", padx=PADDING_LARGE, pady=(15, 8), ipady=10)

        # 注册链接
        reg_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        reg_frame.pack(pady=(0, 20))

        tk.Label(
            reg_frame,
            text="还没有账号？",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
        ).pack(side="left")

        reg_link = tk.Label(
            reg_frame,
            text="立即注册",
            font=Fonts.BODY_BOLD,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
            cursor="hand2",
        )
        reg_link.pack(side="left", padx=(2, 0))
        reg_link.bind("<Button-1>", lambda e: self._goto_register())

        # 绑定回车键
        self.username_entry.bind("<Return>", lambda e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda e: self._handle_login())

    # ============================================================
    # 事件处理
    # ============================================================

    def _toggle_password_visibility(self):
        """切换密码可见性"""
        self._pwd_visible = not self._pwd_visible
        if self._pwd_visible:
            self.password_entry.configure(show="")
            self.pwd_toggle_btn.configure(text="◎", fg=Colors.GOLD_PRIMARY)
        else:
            self.password_entry.configure(show="*")
            self.pwd_toggle_btn.configure(text="◉", fg=Colors.TEXT_SECONDARY)

    def _handle_login(self):
        """处理登录"""
        username = self.username_entry.get()
        password = self.password_entry.get()

        self.error_label.config(text="")

        ok, msg = self.auth.login(username, password)
        if ok:
            self.on_login_success(self.auth)
        else:
            self.error_label.config(text=msg)
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()

    def _goto_register(self):
        """切换到注册页面"""
        self.frame.pack_forget()
        self.on_goto_register()

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        """显示登录页面"""
        self.frame.pack(fill="both", expand=True)
        self.username_entry.delete(0, "end")
        self.password_entry.delete(0, "end")
        self.error_label.config(text="")
        self.username_entry.focus_set()

    def hide(self):
        """隐藏登录页面"""
        self.frame.pack_forget()

    def set_auth(self, auth: AuthManager):
        """外部注入 AuthManager 实例"""
        self.auth.close()
        self.auth = auth
