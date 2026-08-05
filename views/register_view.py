"""
健身计划生成器 — 注册页面
黑金主题注册界面
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from auth.auth import AuthManager


class RegisterView:
    """注册页面"""

    def __init__(self, parent: tk.Tk, on_register_success, on_goto_login):
        """
        parent: 根窗口
        on_register_success: 注册成功并登录后的回调
        on_goto_login: 切换到登录页回调
        """
        self.parent = parent
        self.on_register_success = on_register_success
        self.on_goto_login = on_goto_login
        self.auth = AuthManager()

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def _build_ui(self):
        """构建注册界面"""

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
        tk.Frame(card, bg=Colors.BG_SECONDARY, height=25).pack()

        # 标题
        title_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        title_frame.pack(fill="x", padx=PADDING_LARGE)

        tk.Label(
            title_frame,
            text="创建账号",
            font=Fonts.TITLE_PAGE,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
        ).pack()

        tk.Label(
            title_frame,
            text="设置你的专属健身账号",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
        ).pack(pady=(0, 5))

        # 分割线
        sep = tk.Frame(card, bg=Colors.GOLD_PRIMARY, height=2, width=40)
        sep.pack(pady=(0, 12))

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
        ).pack(fill="x", padx=PADDING_LARGE, pady=(10, 4))

        # 密码行容器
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

        # 确认密码
        tk.Label(
            card,
            text="确认密码",
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SECONDARY,
            anchor="w",
        ).pack(fill="x", padx=PADDING_LARGE, pady=(10, 4))

        # 确认密码行容器
        confirm_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        confirm_frame.pack(fill="x", padx=PADDING_LARGE)

        self.confirm_entry = tk.Entry(
            confirm_frame,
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
        self.confirm_entry.pack(side="left", fill="x", expand=True, ipady=8)

        self._confirm_visible = False
        self.confirm_toggle_btn = tk.Label(
            confirm_frame,
            text="◉",
            font=("Segoe UI Symbol", 14),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_TERTIARY,
            cursor="hand2",
            width=2,
        )
        self.confirm_toggle_btn.pack(side="left", ipady=7, padx=(0, 0))
        self.confirm_toggle_btn.bind("<Button-1>", lambda e: self._toggle_confirm_visibility())

        # 错误提示
        self.error_label = tk.Label(
            card,
            text="",
            font=Fonts.SMALL,
            fg=Colors.ERROR,
            bg=Colors.BG_SECONDARY,
        )
        self.error_label.pack(fill="x", padx=PADDING_LARGE, pady=(8, 0))

        # 提示信息
        tk.Label(
            card,
            text="注册即表示同意本软件仅在本机使用",
            font=Fonts.SMALL,
            fg=Colors.TEXT_DISABLED,
            bg=Colors.BG_SECONDARY,
        ).pack(pady=(10, 0))

        # 注册按钮
        self.register_btn = tk.Button(
            card,
            text="注 册",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN,
            bg=Colors.GOLD_PRIMARY,
            activeforeground=Colors.BG_MAIN,
            activebackground=Colors.GOLD_ACTIVE,
            relief="flat",
            cursor="hand2",
            command=self._handle_register,
        )
        self.register_btn.pack(fill="x", padx=PADDING_LARGE, pady=(12, 8), ipady=10)

        # 返回登录
        back_frame = tk.Frame(card, bg=Colors.BG_SECONDARY)
        back_frame.pack(pady=(0, 20))

        tk.Label(
            back_frame,
            text="已有账号？",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
        ).pack(side="left")

        login_link = tk.Label(
            back_frame,
            text="返回登录",
            font=Fonts.BODY_BOLD,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
            cursor="hand2",
        )
        login_link.pack(side="left", padx=(2, 0))
        login_link.bind("<Button-1>", lambda e: self._goto_login())

        # 绑定回车
        self.username_entry.bind("<Return>", lambda e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda e: self.confirm_entry.focus_set())
        self.confirm_entry.bind("<Return>", lambda e: self._handle_register())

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

    def _toggle_confirm_visibility(self):
        """切换确认密码可见性"""
        self._confirm_visible = not self._confirm_visible
        if self._confirm_visible:
            self.confirm_entry.configure(show="")
            self.confirm_toggle_btn.configure(text="◎", fg=Colors.GOLD_PRIMARY)
        else:
            self.confirm_entry.configure(show="*")
            self.confirm_toggle_btn.configure(text="◉", fg=Colors.TEXT_SECONDARY)

    def _handle_register(self):
        """处理注册"""
        username = self.username_entry.get()
        password = self.password_entry.get()
        confirm = self.confirm_entry.get()

        self.error_label.config(text="")

        ok, msg = self.auth.register(username, password, confirm)
        if ok:
            # 注册成功后自动登录
            login_ok, login_msg = self.auth.login(username, password)
            if login_ok:
                self.on_register_success(self.auth)
            else:
                self.error_label.config(text="自动登录失败，请返回登录页面重试")
        else:
            self.error_label.config(text=msg)

    def _goto_login(self):
        """切换到登录页面"""
        self.frame.pack_forget()
        self.on_goto_login()

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        """显示注册页面"""
        self.frame.pack(fill="both", expand=True)
        self.username_entry.delete(0, "end")
        self.password_entry.delete(0, "end")
        self.confirm_entry.delete(0, "end")
        self.error_label.config(text="")
        self.username_entry.focus_set()

    def hide(self):
        """隐藏注册页面"""
        self.frame.pack_forget()
