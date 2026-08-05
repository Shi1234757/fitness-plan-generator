"""
健身计划生成器 — 动作库页面
浏览、搜索内置动作 + 添加自定义动作
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from db.database import is_allowed_video_url


class ExerciseView:
    """动作库页面"""

    EXERCISE_CATEGORIES = ["力量", "有氧", "柔韧"]
    CATEGORY_COLORS = {
        "力量": Colors.GOLD_PRIMARY,
        "有氧": Colors.SUCCESS,
        "柔韧": "#6B8E23",
    }

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.exercises = []
        self.filtered_exercises = []

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def _on_mousewheel(self, event):
        """Listbox 鼠标滚轮滚动"""
        self.listbox.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _bind_mousewheel_recursive(self, widget):
        """递归绑定鼠标滚轮事件到组件及其所有子组件"""
        widget.bind("<MouseWheel>", self._on_mousewheel)
        for child in widget.winfo_children():
            self._bind_mousewheel_recursive(child)

    def _build_ui(self):
        """构建UI"""
        # 左列：列表
        left_panel = tk.Frame(self.frame, bg=Colors.BG_MAIN, width=300)
        left_panel.pack(side="left", fill="y")
        left_panel.pack_propagate(False)

        # 搜索框
        search_frame = tk.Frame(left_panel, bg=Colors.BG_MAIN)
        search_frame.pack(fill="x", padx=15, pady=(15, 8))

        self.search_var = tk.StringVar()

        search_entry = tk.Entry(
            search_frame,
            textvariable=self.search_var,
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
        search_entry.pack(fill="x", ipady=6)
        # 占位文字
        self._add_placeholder(search_entry, "搜索动作名称...")

        # 分类筛选按钮
        cat_frame = tk.Frame(left_panel, bg=Colors.BG_MAIN)
        cat_frame.pack(fill="x", padx=15, pady=(0, 8))

        self.cat_buttons = {}
        for cat in ["全部"] + self.EXERCISE_CATEGORIES:
            btn = tk.Button(
                cat_frame,
                text=cat,
                font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY,
                bg=Colors.BG_TERTIARY if cat != "全部" else Colors.GOLD_PRIMARY,
                activeforeground=Colors.GOLD_PRIMARY,
                activebackground=Colors.BG_TERTIARY,
                relief="flat",
                cursor="hand2",
                padx=8,
                pady=4,
                bd=0,
                command=lambda c=cat: self._filter_by_category(c),
            )
            btn.pack(side="left", padx=(0, 4))
            self.cat_buttons[cat] = btn

        # 动作列表
        self.listbox = tk.Listbox(
            left_panel,
            font=Fonts.BODY,
            bg=Colors.BG_TERTIARY,
            fg=Colors.TEXT_PRIMARY,
            selectbackground=Colors.GOLD_PRIMARY,
            selectforeground=Colors.BG_MAIN,
            activestyle="none",
            relief="flat",
            bd=0,
            highlightthickness=0,
        )
        self.listbox.pack(fill="both", expand=True, padx=15, pady=(0, 8))
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        # 鼠标滚轮滚动支持 — 递归绑定到所有子组件
        self._bind_mousewheel_recursive(left_panel)
        self._bind_mousewheel_recursive(self.frame)

        # 搜索trace — 必须在listbox创建之后注册，避免初始化时触发
        self.search_var.trace_add("write", lambda *a: self._on_search())

        # 添加按钮
        add_btn = tk.Button(
            left_panel,
            text="+ 添加新动作",
            font=Fonts.BODY_BOLD,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
            activeforeground=Colors.GOLD_HOVER,
            activebackground=Colors.BG_TERTIARY,
            relief="flat",
            cursor="hand2",
            padx=15,
            pady=8,
            bd=0,
            command=self._open_add_form,
        )
        add_btn.pack(fill="x", padx=15, pady=(0, 15))

        # 右列：详情 + 添加表单
        self.right_panel = tk.Frame(self.frame, bg=Colors.BG_MAIN)
        self.right_panel.pack(side="left", fill="both", expand=True)

        self.detail_frame = tk.Frame(self.right_panel, bg=Colors.BG_MAIN)
        self.detail_frame.pack(fill="both", expand=True, padx=(0, 15), pady=15)

        self._show_empty_detail()

    def _add_placeholder(self, entry, placeholder):
        """添占位文字效果"""
        entry.insert(0, placeholder)
        entry.config(fg=Colors.TEXT_DISABLED)

        def on_focus_in(e):
            if entry.get() == placeholder:
                entry.delete(0, "end")
                entry.config(fg=Colors.TEXT_PRIMARY)

        def on_focus_out(e):
            if entry.get() == "":
                entry.insert(0, placeholder)
                entry.config(fg=Colors.TEXT_DISABLED)

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)

    # ============================================================
    # 数据加载
    # ============================================================

    def _load_exercises(self):
        """加载动作数据"""
        self.exercises = self.auth.db.get_all_exercises()
        self.filtered_exercises = self.exercises
        self._refresh_list()

    def _refresh_list(self):
        """刷新列表"""
        self.listbox.delete(0, "end")
        for i, ex in enumerate(self.filtered_exercises):
            category = ex.get("category", "")
            tag = f"[{category[0] if category else '?'}]"
            is_builtin = "" if ex.get("is_builtin") else " *"
            self.listbox.insert("end", f"{tag} {ex['name']}{is_builtin}")

            # 分类颜色
            color = self.CATEGORY_COLORS.get(category, Colors.TEXT_PRIMARY)
            self.listbox.itemconfig(i, fg=color)

    def _on_search(self):
        """搜索过滤"""
        keyword = self.search_var.get().strip()
        placeholder = "搜索动作名称..."
        if not keyword or keyword == placeholder:
            self.filtered_exercises = self.exercises
        else:
            self.filtered_exercises = [
                ex for ex in self.exercises
                if keyword.lower() in ex["name"].lower()
                or keyword.lower() in ex.get("target_muscle", "").lower()
            ]
        self._refresh_list()

    def _filter_by_category(self, category):
        """按分类筛选"""
        for cat, btn in self.cat_buttons.items():
            if cat == category:
                btn.config(fg=Colors.BG_MAIN, bg=Colors.GOLD_PRIMARY)
            else:
                btn.config(fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY)

        if category == "全部":
            self.filtered_exercises = self.exercises
        else:
            self.filtered_exercises = [
                ex for ex in self.exercises
                if ex.get("category") == category
            ]
        self._refresh_list()

    # ============================================================
    # 详情展示
    # ============================================================

    def _on_select(self, event):
        """选中动作时显示详情"""
        selection = self.listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        if idx >= len(self.filtered_exercises):
            return

        ex = self.filtered_exercises[idx]
        self._show_detail(ex)

    def _show_detail(self, ex):
        """显示动作详情"""
        for widget in self.detail_frame.winfo_children():
            widget.destroy()

        card = tk.Frame(self.detail_frame, bg=Colors.BG_SECONDARY)
        card.pack(fill="both", expand=True)

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_LARGE)

        # 动作名
        tk.Label(inner, text=ex["name"], font=Fonts.TITLE_LARGE,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY,
                 anchor="w").pack(fill="x")

        # 分类和肌群标签
        tags = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        tags.pack(fill="x", pady=(6, 12))

        cat_color = self.CATEGORY_COLORS.get(ex.get("category", ""), Colors.GOLD_PRIMARY)
        tk.Label(tags, text=f" {ex.get('category', '')} ", font=Fonts.SMALL,
                 fg=Colors.BG_MAIN, bg=cat_color, padx=6, pady=2).pack(side="left")

        tk.Label(tags, text=f" 目标肌群：{ex.get('target_muscle', '')}",
                 font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                 bg=Colors.BG_SECONDARY).pack(side="left", padx=8)

        if not ex.get("is_builtin"):
            tk.Label(tags, text=" [自定义]", font=Fonts.SMALL,
                     fg=Colors.WARNING, bg=Colors.BG_SECONDARY).pack(side="left")

        # 视频链接按钮
        video_url = ex.get("video_url", "")
        if video_url and video_url.strip():
            self._render_video_button(inner, video_url.strip())

        # 描述
        self._render_section(inner, "动作描述", ex.get("description", ""))

        # 动作要领
        self._render_section(inner, "动作要领", ex.get("steps", ""))

        # 防受伤指南
        self._render_section(inner, "安全提示与防受伤指南", ex.get("safety_tips", ""), Colors.WARNING)

        # 删除按钮（仅自定义动作）
        if not ex.get("is_builtin"):
            del_btn = tk.Button(
                inner,
                text="删除此动作",
                font=Fonts.SMALL,
                fg=Colors.ERROR,
                bg=Colors.BG_SECONDARY,
                activeforeground=Colors.ERROR,
                activebackground=Colors.BG_TERTIARY,
                relief="flat",
                cursor="hand2",
                bd=0,
                command=lambda: self._delete_exercise(ex),
            )
            del_btn.pack(anchor="w", pady=(12, 0))

    def _render_video_button(self, parent, url):
        """渲染教学视频链接按钮"""
        vid_frame = tk.Frame(parent, bg=Colors.BG_SECONDARY)
        vid_frame.pack(fill="x", pady=(10, 0))

        btn = tk.Button(
            vid_frame,
            text="▶ 观看教学视频",
            font=Fonts.BODY,
            fg=Colors.BG_MAIN,
            bg=Colors.SUCCESS,
            activeforeground=Colors.BG_MAIN,
            activebackground=Colors.TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            bd=0,
            padx=16, pady=6,
            command=lambda: webbrowser.open(url),
        )
        btn.pack(side="left")

        # 截断显示 URL
        display_url = url if len(url) <= 60 else url[:57] + "..."
        tk.Label(
            vid_frame,
            text=display_url,
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
            anchor="w",
        ).pack(side="left", padx=8)

    def _render_section(self, parent, title, content, color=Colors.TEXT_PRIMARY):
        """渲染一个段落"""
        sec = tk.Frame(parent, bg=Colors.BG_SECONDARY)
        sec.pack(fill="x", pady=(8, 0))

        tk.Label(sec, text=title, font=Fonts.BODY_BOLD,
                 fg=color, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        if content:
            tk.Label(sec, text=content, font=Fonts.BODY,
                     fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
                     anchor="w", justify="left", wraplength=380,
                     padx=10, pady=8).pack(fill="x", pady=(4, 0))

    def _show_empty_detail(self):
        """空详情提示"""
        for widget in self.detail_frame.winfo_children():
            widget.destroy()
        card = tk.Frame(self.detail_frame, bg=Colors.BG_SECONDARY)
        card.pack(fill="both", expand=True)
        tk.Label(
            card,
            text="← 从左侧列表选择一个动作查看详情",
            font=Fonts.BODY,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_SECONDARY,
        ).pack(expand=True)

    # ============================================================
    # 添加动作
    # ============================================================

    def _open_add_form(self):
        """打开添加动作表单"""
        for widget in self.detail_frame.winfo_children():
            widget.destroy()

        card = tk.Frame(self.detail_frame, bg=Colors.BG_SECONDARY)
        card.pack(fill="both", expand=True)

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_LARGE)

        tk.Label(inner, text="添加新动作", font=Fonts.TITLE_LARGE,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        # 表单字段
        fields = [
            ("name", "动作名称 *", ""),
            ("target_muscle", "目标肌群 *", ""),
            ("category", "分类", "力量"),
            ("description", "动作描述 *", ""),
            ("steps", "动作要领步骤", ""),
            ("safety_tips", "安全提示 / 防受伤指南", ""),
            ("video_url", "教学视频链接（可选，限抖音/哔哩哔哩/快手等国内平台）", ""),
        ]

        entries = {}
        for field_key, label, default in fields:
            tk.Label(inner, text=label, font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                     anchor="w").pack(fill="x", pady=(8, 2))

            if field_key == "category":
                var = tk.StringVar(value=default)
                entries[field_key] = var
                cat_select = tk.Frame(inner, bg=Colors.BG_SECONDARY)
                cat_select.pack(fill="x")
                for cat in self.EXERCISE_CATEGORIES:
                    rb = tk.Radiobutton(
                        cat_select, text=cat, variable=var, value=cat,
                        font=Fonts.SMALL, fg=Colors.TEXT_PRIMARY,
                        bg=Colors.BG_SECONDARY, selectcolor=Colors.BG_TERTIARY,
                        activeforeground=Colors.GOLD_PRIMARY,
                        activebackground=Colors.BG_SECONDARY,
                    )
                    rb.pack(side="left", padx=(0, 10))
            elif field_key in ("steps", "safety_tips"):
                text_widget = tk.Text(
                    inner, font=Fonts.BODY, bg=Colors.BG_TERTIARY,
                    fg=Colors.TEXT_PRIMARY, relief="flat", bd=0,
                    height=3, wrap="word",
                    highlightthickness=1,
                    highlightbackground=Colors.BORDER,
                    insertbackground=Colors.GOLD_PRIMARY,
                )
                text_widget.pack(fill="x")
                entries[field_key] = text_widget
            else:
                entry = tk.Entry(
                    inner, font=Fonts.BODY, bg=Colors.BG_TERTIARY,
                    fg=Colors.TEXT_PRIMARY, relief="flat", bd=0,
                    insertbackground=Colors.GOLD_PRIMARY,
                    highlightthickness=1,
                    highlightbackground=Colors.BORDER,
                    highlightcolor=Colors.GOLD_PRIMARY,
                )
                entry.pack(fill="x", ipady=6)
                entries[field_key] = entry

        # 错误提示
        self.add_error = tk.Label(inner, text="", font=Fonts.SMALL,
                                   fg=Colors.ERROR, bg=Colors.BG_SECONDARY)
        self.add_error.pack(fill="x", pady=(6, 0))

        # 按钮
        btn_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        btn_frame.pack(fill="x", pady=(12, 0))

        tk.Button(
            btn_frame, text="确认添加", font=Fonts.BODY_BOLD,
            fg=Colors.BG_MAIN, bg=Colors.GOLD_PRIMARY,
            activeforeground=Colors.BG_MAIN, activebackground=Colors.GOLD_ACTIVE,
            relief="flat", cursor="hand2", padx=20, pady=8, bd=0,
            command=lambda: self._add_exercise(entries),
        ).pack(side="left")

        tk.Button(
            btn_frame, text="取消", font=Fonts.BODY,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
            activeforeground=Colors.ERROR, activebackground=Colors.BG_SECONDARY,
            relief="flat", cursor="hand2", padx=15, pady=8, bd=0,
            command=lambda: self._show_empty_detail(),
        ).pack(side="left", padx=10)

    def _add_exercise(self, entries):
        """提交添加动作"""
        # 获取值
        name = entries["name"].get().strip() if hasattr(entries["name"], "get") else ""
        target = entries["target_muscle"].get().strip() if hasattr(entries["target_muscle"], "get") else ""
        category = entries["category"].get() if isinstance(entries["category"], tk.StringVar) else entries["category"]
        desc = entries["description"].get().strip() if hasattr(entries["description"], "get") else ""
        steps = entries["steps"].get("1.0", "end-1c").strip()
        safety = entries["safety_tips"].get("1.0", "end-1c").strip()

        # 视频链接字段处理
        video_entry = entries.get("video_url")
        if video_entry and hasattr(video_entry, "get"):
            video_url = video_entry.get().strip()
        else:
            video_url = ""

        if not name or not target or not desc:
            self.add_error.config(text="请填写动作名称、目标肌群和描述")
            return

        if video_url and not is_allowed_video_url(video_url):
            self.add_error.config(text="教学视频仅支持抖音、哔哩哔哩、快手等国内平台链接")
            return

        user_id = self.auth.get_current_user_id()
        ok, msg = self.auth.db.add_user_exercise(
            user_id, name, target, desc, steps, safety, category, video_url
        )

        if ok:
            self._load_exercises()
            self._show_empty_detail()
            # 显示成功提示
            # (静默处理)
        else:
            self.add_error.config(text=msg)

    def _delete_exercise(self, ex):
        """删除自定义动作"""
        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要删除动作「{ex['name']}」吗？\n此操作不可恢复。",
        )
        if confirm:
            user_id = self.auth.get_current_user_id()
            ok, msg = self.auth.db.delete_exercise(ex["id"], user_id)
            if ok:
                self._load_exercises()
                self._show_empty_detail()

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        self.frame.pack(fill="both", expand=True)
        self._load_exercises()

    def hide(self):
        self.frame.pack_forget()
