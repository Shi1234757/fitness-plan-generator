"""
健身计划生成器 — 新用户引导向导
4 步引导流程:
Step 1: 欢迎页
Step 2: 身体信息
Step 3: 目标、强度与饮食偏好
Step 4: 确认并开始使用
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL,
    ACTIVITY_LEVELS, INTENSITY_LEVELS,
)
from views.scrolled_frame import ScrolledFrame

# 常见过敏源和忌口
ALLERGY_OPTIONS = [
    "鸡蛋", "牛奶", "花生", "海鲜", "虾蟹", "大豆",
    "麸质(小麦)", "坚果", "芝麻", "芒果",
]
DISLIKE_OPTIONS = [
    "辛辣", "油腻", "生冷", "腌制", "甜食",
    "内脏", "肥肉", "香菜", "苦瓜", "青椒",
]


class OnboardingView:
    """新用户引导向导 — 4 步全屏覆盖"""

    STEP_LABELS = ["欢迎", "身体信息", "目标与偏好", "确认开始"]

    def __init__(self, parent: tk.Tk, db, auth_manager, on_complete):
        self.parent = parent
        self.db = db
        self.auth = auth_manager
        self.user = auth_manager.current_user
        self.on_complete = on_complete
        self.current_step = 0

        # 临时数据
        self.temp_data = {
            "height": "",
            "weight": "",
            "age": "",
            "gender": "男",
            "occupation": "",
            "activity_level": "久坐不动",
            "goal": "减脂",
            "intensity_level": "标准",
            "allergies": [],
            "dislikes": [],
        }

        # 过敏源复选框变量
        self.allergy_vars = {}
        self.dislike_vars = {}

        self._build_ui()

    # ============================================================
    # 主界面
    # ============================================================

    def _build_ui(self):
        """构建全屏引导界面"""
        self.frame = tk.Frame(self.parent, bg=Colors.BG_MAIN)

        # 顶部进度条区域
        self._build_progress_bar()

        # 中部可滚动内容区
        self.scrolled = ScrolledFrame(self.frame)
        self.scrolled.pack(fill="both", expand=True)
        self.content_area = self.scrolled.inner

        # 底部导航按钮
        self._build_navigation()

        # 构建各步骤内容
        self._build_step1()
        self._build_step2()
        self._build_step3()
        self._build_step4()

        # 显示第一步
        self._go_step(0)

        # 延迟刷新滚动区域并绑定所有子组件滚轮
        self.frame.after(100, self._refresh_scrolled)

    def _build_progress_bar(self):
        """构建顶部进度条"""
        self.progress_frame = tk.Frame(self.frame, bg=Colors.BG_SIDEBAR, height=80)
        self.progress_frame.pack(fill="x")
        self.progress_frame.pack_propagate(False)

        # 品牌标识
        tk.Label(
            self.progress_frame,
            text="FITNESS",
            font=("Microsoft YaHei", 18, "bold"),
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SIDEBAR,
        ).pack(side="left", padx=20, pady=5)

        # 跳过按钮
        self.skip_btn = tk.Button(
            self.progress_frame,
            text="跳过引导 →",
            font=Fonts.SMALL,
            fg=Colors.TEXT_DISABLED,
            bg=Colors.BG_SIDEBAR,
            activeforeground=Colors.GOLD_PRIMARY,
            activebackground=Colors.BG_SIDEBAR,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self._skip_onboarding,
        )
        self.skip_btn.pack(side="right", padx=15)

        # 步骤指示器 Canvas
        self.step_canvas = tk.Canvas(
            self.progress_frame,
            bg=Colors.BG_SIDEBAR,
            height=30,
            highlightthickness=0,
        )
        self.step_canvas.pack(side="right", padx=15)
        self.step_canvas.bind("<Configure>", lambda e: self._draw_progress())

    def _draw_progress(self):
        """绘制步骤指示圆点"""
        self.step_canvas.delete("all")
        w = self.step_canvas.winfo_width() or 300
        h = 30
        cx_positions = [w * 0.15, w * 0.38, w * 0.61, w * 0.84]
        r = 8

        for i in range(4):
            cx = cx_positions[i]
            cy = h // 2

            # 连接线
            if i < 3:
                line_color = Colors.GOLD_PRIMARY if i < self.current_step else Colors.BORDER_LIGHT
                self.step_canvas.create_line(
                    cx + r + 4, cy, cx_positions[i + 1] - r - 4, cy,
                    fill=line_color, width=2,
                )

            # 圆点
            if i < self.current_step:
                fill = Colors.SUCCESS
            elif i == self.current_step:
                fill = Colors.GOLD_PRIMARY
            else:
                fill = Colors.BG_TERTIARY

            self.step_canvas.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                fill=fill, outline="",
            )

            # 标签
            label_color = Colors.GOLD_PRIMARY if i <= self.current_step else Colors.TEXT_DISABLED
            self.step_canvas.create_text(
                cx, cy + r + 10,
                text=self.STEP_LABELS[i],
                fill=label_color,
                font=("Microsoft YaHei", 7),
            )

    # ============================================================
    # Step 1: 欢迎页
    # ============================================================

    def _build_step1(self):
        """欢迎页面 — 使用 pack 自上而下布局，适配滚动容器"""
        step = tk.Frame(self.content_area, bg=Colors.BG_MAIN)
        self.step1_frame = step

        inner = tk.Frame(step, bg=Colors.BG_MAIN)
        inner.pack(anchor="n", fill="x", padx=PADDING_LARGE * 2, pady=PADDING_LARGE * 3)

        tk.Label(
            inner, text="欢迎使用\n健身计划生成器",
            font=("Microsoft YaHei", 32, "bold"),
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_MAIN,
            justify="center",
        ).pack(pady=(0, 10))

        tk.Label(
            inner,
            text="接下来只需 4 步，我们将为您\n量身定制专属的健身与饮食计划",
            font=Fonts.TITLE_CARD,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
            justify="center",
        ).pack(pady=(0, 30))

        features_frame = tk.Frame(inner, bg=Colors.BG_MAIN)
        features_frame.pack(fill="x")

        features = [
            ("💪", "个性化训练计划"),
            ("🍽", "智能饮食推荐"),
            ("📊", "进度追踪分析"),
        ]
        for icon, text in features:
            row = tk.Frame(features_frame, bg=Colors.BG_SECONDARY)
            row.pack(fill="x", pady=5, ipadx=20, ipady=8)

            tk.Label(
                row, text=icon, font=("Microsoft YaHei", 20),
                bg=Colors.BG_SECONDARY,
            ).pack(side="left", padx=(15, 10))

            tk.Label(
                row, text=text, font=Fonts.BODY,
                fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
            ).pack(side="left")

            tk.Label(
                row, text="✓", font=("Microsoft YaHei", 14),
                fg=Colors.SUCCESS, bg=Colors.BG_SECONDARY,
            ).pack(side="right", padx=15)

    # ============================================================
    # Step 2: 身体信息
    # ============================================================

    def _build_step2(self):
        """身体信息表单 — 自适应分辨率"""
        step = tk.Frame(self.content_area, bg=Colors.BG_MAIN)
        self.step2_frame = step

        # 内容容器：宽度自适应，高度由内容决定
        card = tk.Frame(step, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", expand=False,
                  padx=PADDING_LARGE * 2, pady=PADDING_LARGE)

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", expand=False,
                   padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        tk.Label(
            inner, text="请填写您的基本信息",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_LARGE))

        # 身高、体重、年龄 — 自适应三列
        row1 = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        row1.pack(fill="x", pady=(0, PADDING_MEDIUM))
        row1.grid_columnconfigure(0, weight=1)
        row1.grid_columnconfigure(1, weight=1)
        row1.grid_columnconfigure(2, weight=1)
        self.height_var = self._make_field(row1, "身高 (cm)", "height", 0)
        self.weight_var = self._make_field(row1, "体重 (kg)", "weight", 1)
        self.age_var = self._make_field(row1, "年龄", "age", 2)

        # 性别
        row2 = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        row2.pack(fill="x", pady=(0, PADDING_MEDIUM))
        tk.Label(
            row2, text="性别", font=Fonts.BODY,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY, width=10, anchor="w",
        ).pack(side="left", padx=(0, PADDING_SMALL))
        self.gender_var = tk.StringVar(value="男")
        for g in ["男", "女"]:
            tk.Radiobutton(
                row2, text=g, variable=self.gender_var, value=g,
                font=Fonts.BODY, fg=Colors.TEXT_PRIMARY,
                bg=Colors.BG_SECONDARY, selectcolor=Colors.BG_SECONDARY,
                activebackground=Colors.BG_SECONDARY,
                activeforeground=Colors.GOLD_PRIMARY,
            ).pack(side="left", padx=(0, 20))

        # 职业
        row3 = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        row3.pack(fill="x", pady=(0, PADDING_MEDIUM))
        tk.Label(
            row3, text="职业", font=Fonts.BODY,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY, width=10, anchor="w",
        ).pack(side="left", padx=(0, PADDING_SMALL))
        self.occupation_var = tk.StringVar()
        occ_entry = tk.Entry(
            row3, textvariable=self.occupation_var, font=Fonts.BODY,
            bg=Colors.BG_TERTIARY, fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=Colors.BORDER_LIGHT,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        occ_entry.pack(side="left", fill="x", expand=True, ipady=6)

        # 运动量
        tk.Label(
            inner, text="近期运动量", font=Fonts.BODY_BOLD,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(PADDING_LARGE, PADDING_SMALL))

        self.activity_var = tk.StringVar(value="久坐不动")
        for label, desc in ACTIVITY_LEVELS:
            rb_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
            rb_frame.pack(anchor="w", pady=2)
            tk.Radiobutton(
                rb_frame, text=label, variable=self.activity_var, value=label,
                font=Fonts.BODY_BOLD, fg=Colors.GOLD_PRIMARY,
                bg=Colors.BG_SECONDARY, selectcolor=Colors.BG_SECONDARY,
                activebackground=Colors.BG_SECONDARY,
                activeforeground=Colors.GOLD_PRIMARY,
            ).pack(side="left")
            tk.Label(
                rb_frame, text=f"— {desc}", font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
            ).pack(side="left", padx=(4, 0))

    def _make_field(self, parent, label_text, field_key, col):
        """创建标签+输入框字段，使用 grid 布局，返回 StringVar"""
        container = tk.Frame(parent, bg=Colors.BG_SECONDARY)
        container.grid(row=0, column=col, sticky="ew",
                       padx=(0 if col == 0 else PADDING_MEDIUM, 0))

        tk.Label(
            container, text=label_text, font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w")

        var = tk.StringVar()
        entry = tk.Entry(
            container, textvariable=var, font=Fonts.BODY,
            bg=Colors.BG_TERTIARY, fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=Colors.BORDER_LIGHT,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        entry.pack(fill="x", ipady=6, pady=(2, 0))
        return var

    # ============================================================
    # Step 3: 目标、强度与饮食偏好
    # ============================================================

    def _build_step3(self):
        """训练目标 + 强度 + 饮食偏好 — 自适应"""
        step = tk.Frame(self.content_area, bg=Colors.BG_MAIN)
        self.step3_frame = step

        # 内容区直接填充（外层已有滚动）
        inner = tk.Frame(step, bg=Colors.BG_MAIN)
        inner.pack(fill="x", padx=PADDING_LARGE * 2, pady=PADDING_LARGE)

        # --- 训练目标 ---
        goal_card = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        goal_card.pack(fill="x", pady=(0, PADDING_MEDIUM))

        goal_inner = tk.Frame(goal_card, bg=Colors.BG_SECONDARY)
        goal_inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_LARGE)

        tk.Label(
            goal_inner, text="🎯 训练目标",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_SMALL))

        self.goal_var = tk.StringVar(value="减脂")
        self.goal_cards = []

        goals_frame = tk.Frame(goal_inner, bg=Colors.BG_SECONDARY)
        goals_frame.pack(fill="x")

        goals = [
            ("减脂", "🏃", "减少体脂，保持肌肉"),
            ("增肌", "💪", "增加肌肉量，练就强壮体型"),
            ("维持", "⚖️", "保持当前体型与体重"),
        ]
        for i, (goal, icon, desc) in enumerate(goals):
            card = tk.Frame(
                goals_frame, bg=Colors.BG_TERTIARY,
                highlightthickness=2,
                highlightbackground=Colors.BORDER_LIGHT,
                cursor="hand2",
            )
            card.pack(side="left", expand=True, fill="both",
                      padx=(0 if i == 0 else PADDING_MEDIUM, 0 if i == 2 else PADDING_MEDIUM),
                      pady=PADDING_SMALL)

            card_inner = tk.Frame(card, bg=Colors.BG_TERTIARY)
            card_inner.pack(fill="both", expand=True, padx=PADDING_MEDIUM, pady=PADDING_MEDIUM)

            tk.Label(
                card_inner, text=icon, font=("Microsoft YaHei", 28),
                bg=Colors.BG_TERTIARY,
            ).pack(pady=(8, 5))

            tk.Label(
                card_inner, text=goal, font=Fonts.BODY_BOLD,
                fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY,
            ).pack()

            tk.Label(
                card_inner, text=desc, font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY,
            ).pack(pady=(5, 5))

            check = tk.Label(
                card_inner, text="", font=("Microsoft YaHei", 12, "bold"),
                fg=Colors.SUCCESS, bg=Colors.BG_TERTIARY,
            )
            check.pack()

            card.bind("<Button-1>", lambda e, g=goal: self._select_onboarding_goal(g))
            card_inner.bind("<Button-1>", lambda e, g=goal: self._select_onboarding_goal(g))
            for child in card_inner.winfo_children():
                child.bind("<Button-1>", lambda e, g=goal: self._select_onboarding_goal(g))

            self.goal_cards.append({"frame": card, "check": check, "goal": goal})

        self._update_onboarding_goal_cards()

        # --- 强度档位 ---
        self.intensity_card = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        self.intensity_card.pack(fill="x", pady=(0, PADDING_MEDIUM))

        self.intensity_inner = tk.Frame(self.intensity_card, bg=Colors.BG_SECONDARY)
        self.intensity_inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_LARGE)

        self.intensity_title_label = tk.Label(
            self.intensity_inner, text="",
            font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        )
        self.intensity_title_label.pack(anchor="w", pady=(0, PADDING_SMALL))

        self.intensity_cards_frame = tk.Frame(self.intensity_inner, bg=Colors.BG_SECONDARY)
        self.intensity_cards_frame.pack(fill="x")

        self.intensity_var = tk.StringVar(value="标准")
        self._onboarding_intensity_cards = []

        # --- 饮食偏好 ---
        diet_card = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        diet_card.pack(fill="x")

        diet_inner = tk.Frame(diet_card, bg=Colors.BG_SECONDARY)
        diet_inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_LARGE)

        tk.Label(
            diet_inner, text="🍽 饮食偏好（可多选，后续可修改）",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_SMALL))

        tk.Label(
            diet_inner, text="过敏源（选中后饮食计划将自动排除含该成分的套餐）",
            font=Fonts.BODY_BOLD, fg=Colors.WARNING, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_SMALL))

        self.allergy_check_frame = tk.Frame(diet_inner, bg=Colors.BG_SECONDARY)
        self.allergy_check_frame.pack(fill="x", pady=(0, PADDING_SMALL))

        for item in ALLERGY_OPTIONS:
            var = tk.BooleanVar(value=False)
            self.allergy_vars[item] = var

        self._render_checkboxes(self.allergy_check_frame, ALLERGY_OPTIONS,
                                self.allergy_vars, 4)

        tk.Label(
            diet_inner, text="忌口 / 不喜欢",
            font=Fonts.BODY_BOLD, fg=Colors.WARNING, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(PADDING_MEDIUM, PADDING_SMALL))

        self.dislike_check_frame = tk.Frame(diet_inner, bg=Colors.BG_SECONDARY)
        self.dislike_check_frame.pack(fill="x")

        for item in DISLIKE_OPTIONS:
            var = tk.BooleanVar(value=False)
            self.dislike_vars[item] = var

        self._render_checkboxes(self.dislike_check_frame, DISLIKE_OPTIONS,
                                self.dislike_vars, 4)

        # 初始化强度选择
        self._refresh_onboarding_intensity()

    def _render_checkboxes(self, parent, options, var_dict, cols):
        """渲染多选复选框"""
        for i, item in enumerate(options):
            row = i // cols
            col = i % cols
            cb = tk.Checkbutton(
                parent, text=item, variable=var_dict[item],
                font=Fonts.SMALL,
                fg=Colors.TEXT_PRIMARY,
                bg=Colors.BG_SECONDARY,
                selectcolor=Colors.BG_TERTIARY,
                activebackground=Colors.BG_SECONDARY,
                activeforeground=Colors.GOLD_PRIMARY,
            )
            # 简单网格布局
            cb.grid(row=row, column=col, sticky="w", padx=5, pady=2)

    def _select_onboarding_goal(self, goal):
        """选择训练目标"""
        self.goal_var.set(goal)
        self._update_onboarding_goal_cards()
        self._refresh_onboarding_intensity()

    def _update_onboarding_goal_cards(self):
        """更新目标卡片选中状态"""
        selected = self.goal_var.get()
        for cd in self.goal_cards:
            is_selected = cd["goal"] == selected
            color = Colors.GOLD_PRIMARY if is_selected else Colors.BORDER_LIGHT
            cd["frame"].configure(highlightbackground=color)
            if is_selected:
                cd["check"].configure(text="✓")
            else:
                cd["check"].configure(text="")

    def _refresh_onboarding_intensity(self):
        """根据目标刷新强度选项"""
        goal = self.goal_var.get()
        self.intensity_title_label.configure(text=f"⚡「{goal}」强度档位")

        # 清空旧卡片
        for w in self.intensity_cards_frame.winfo_children():
            w.destroy()
        self._onboarding_intensity_cards = []

        levels = INTENSITY_LEVELS.get(goal, INTENSITY_LEVELS["减脂"])
        level_labels = [label for label, _ in levels]

        # 保留已选或回退到标准
        current = self.intensity_var.get()
        if current not in level_labels:
            self.intensity_var.set("标准")

        for i, (label, desc) in enumerate(levels):
            card = tk.Frame(
                self.intensity_cards_frame, bg=Colors.BG_TERTIARY,
                highlightthickness=2,
                highlightbackground=Colors.BORDER_LIGHT,
                cursor="hand2",
            )
            card.pack(side="left", expand=True, fill="both",
                      padx=(0 if i == 0 else PADDING_MEDIUM, 0 if i == 2 else PADDING_MEDIUM),
                      pady=PADDING_SMALL)

            card_inner = tk.Frame(card, bg=Colors.BG_TERTIARY)
            card_inner.pack(fill="both", expand=True, padx=PADDING_MEDIUM, pady=PADDING_MEDIUM)

            tk.Label(
                card_inner, text=label, font=Fonts.BODY_BOLD,
                fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY,
            ).pack(pady=(5, 3))

            tk.Label(
                card_inner, text=desc, font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY,
                wraplength=180, justify="left",
            ).pack(pady=(0, 5))

            check = tk.Label(
                card_inner, text="", font=("Microsoft YaHei", 12, "bold"),
                fg=Colors.SUCCESS, bg=Colors.BG_TERTIARY,
            )
            check.pack()

            card.bind("<Button-1>", lambda e, lb=label: self._select_onboarding_intensity(lb))
            card_inner.bind("<Button-1>", lambda e, lb=label: self._select_onboarding_intensity(lb))
            for child in card_inner.winfo_children():
                child.bind("<Button-1>", lambda e, lb=label: self._select_onboarding_intensity(lb))

            self._onboarding_intensity_cards.append(
                {"frame": card, "check": check, "label": label}
            )

        self._update_onboarding_intensity_cards()

    def _select_onboarding_intensity(self, level):
        """选择强度档位"""
        self.intensity_var.set(level)
        self._update_onboarding_intensity_cards()

    def _update_onboarding_intensity_cards(self):
        """更新强度卡片选中状态"""
        selected = self.intensity_var.get()
        for cd in self._onboarding_intensity_cards:
            is_selected = cd["label"] == selected
            color = Colors.GOLD_PRIMARY if is_selected else Colors.BORDER_LIGHT
            cd["frame"].configure(highlightbackground=color)
            if is_selected:
                cd["check"].configure(text="✓")
            else:
                cd["check"].configure(text="")

    def _collect_dietary_prefs(self):
        """收集饮食偏好勾选结果"""
        allergies = [k for k, v in self.allergy_vars.items() if v.get()]
        dislikes = [k for k, v in self.dislike_vars.items() if v.get()]
        return {"allergies": allergies, "dislikes": dislikes}

    # ============================================================
    # Step 4: 确认开始
    # ============================================================

    def _build_step4(self):
        """确认摘要页 — 自适应"""
        step = tk.Frame(self.content_area, bg=Colors.BG_MAIN)
        self.step4_frame = step

        inner = tk.Frame(step, bg=Colors.BG_MAIN)
        inner.pack(expand=True, fill="x", padx=PADDING_LARGE * 2, pady=PADDING_LARGE * 2)

        tk.Label(
            inner, text="确认您的信息",
            font=Fonts.TITLE_PAGE, fg=Colors.GOLD_PRIMARY, bg=Colors.BG_MAIN,
        ).pack(pady=(0, PADDING_LARGE))

        self.summary_card = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        self.summary_card.pack(fill="x", ipadx=30, ipady=20)

        self.summary_label = tk.Label(
            self.summary_card,
            text="",
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SECONDARY,
            justify="left",
        )
        self.summary_label.pack(padx=PADDING_LARGE, pady=PADDING_LARGE)

    def _update_summary(self):
        """更新摘要信息"""
        d = self.temp_data
        prefs = self._collect_dietary_prefs()
        allergies_str = "、".join(prefs["allergies"]) if prefs["allergies"] else "无"
        dislikes_str = "、".join(prefs["dislikes"]) if prefs["dislikes"] else "无"

        summary = (
            f"身高：{d['height']} cm    体重：{d['weight']} kg    年龄：{d['age']} 岁\n"
            f"性别：{d['gender']}    职业：{d['occupation'] or '未填写'}\n"
            f"运动量：{d['activity_level']}\n\n"
            f"训练目标：{d['goal']}    强度：{d['intensity_level']}\n\n"
            f"过敏源：{allergies_str}\n"
            f"忌口：{dislikes_str}"
        )
        self.summary_label.configure(text=summary)

    # ============================================================
    # 导航按钮
    # ============================================================

    def _build_navigation(self):
        """构建底部导航按钮"""
        nav_frame = tk.Frame(self.frame, bg=Colors.BG_MAIN, height=60)
        nav_frame.pack(fill="x", side="bottom")
        nav_frame.pack_propagate(False)

        # 分割线
        tk.Frame(nav_frame, bg=Colors.BORDER, height=1).pack(fill="x")

        btn_frame = tk.Frame(nav_frame, bg=Colors.BG_MAIN)
        btn_frame.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_SMALL)

        self.prev_btn = tk.Button(
            btn_frame, text="← 上一步", command=self._prev_step,
            font=Fonts.BODY, fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_TERTIARY, activebackground=Colors.BORDER_LIGHT,
            activeforeground=Colors.TEXT_PRIMARY,
            relief="flat", bd=0, padx=24, pady=10,
            cursor="hand2",
        )
        self.prev_btn.pack(side="left")

        self.step_hint = tk.Label(
            btn_frame, text="", font=Fonts.SMALL,
            fg=Colors.TEXT_DISABLED, bg=Colors.BG_MAIN,
        )
        self.step_hint.pack(side="left", padx=PADDING_LARGE)

        self.next_btn = tk.Button(
            btn_frame, text="下一步 →", command=self._next_step,
            font=Fonts.BUTTON, fg="#1A1A1A",
            bg=Colors.GOLD_PRIMARY, activebackground=Colors.GOLD_HOVER,
            activeforeground="#1A1A1A",
            relief="flat", bd=0, padx=24, pady=10,
            cursor="hand2",
        )
        self.next_btn.pack(side="right")

    # ============================================================
    # 步骤切换
    # ============================================================

    def _go_step(self, step_idx):
        """跳转到指定步骤"""
        self.current_step = step_idx

        # 隐藏所有步骤
        for f in [self.step1_frame, self.step2_frame,
                   self.step3_frame, self.step4_frame]:
            f.pack_forget()

        steps = [self.step1_frame, self.step2_frame,
                 self.step3_frame, self.step4_frame]
        # 高度由内容自然决定，expand=False 避免与 ScrolledFrame 滚动区域计算冲突
        steps[step_idx].pack(fill="x", expand=False)

        # 更新导航按钮
        self.prev_btn.pack_forget()
        if step_idx > 0:
            self.prev_btn.pack(side="left")

        if step_idx < 3:
            self.next_btn.configure(text="下一步 →", command=self._next_step)
            self.step_hint.configure(text=f"步骤 {step_idx + 1}/4")
            self.skip_btn.pack(side="right", padx=15)
            self.skip_btn.configure(text="跳过引导 →")
        else:
            self.next_btn.configure(text="✓ 开始使用", command=self._complete)
            self.step_hint.configure(text="确认信息无误后即可开始")
            self.skip_btn.pack_forget()
            self._update_summary()

        # 刷新进度条
        self.step_canvas.after(50, self._draw_progress)

        # 切换步骤后刷新滚动区域并重新绑定滚轮
        self.frame.after(50, self._refresh_scrolled)

    def _refresh_scrolled(self):
        """切换步骤后刷新滚动区域并重新绑定滚轮"""
        if self.scrolled:
            self.scrolled.ensure_min_height()
            self.scrolled.refresh()
            self.scrolled.bind_all_mousewheel()
            self.scrolled.scroll_to_top()

    def _next_step(self):
        """进入下一步"""
        if self.current_step == 0:
            # 欢迎页 → 身体信息
            pass
        elif self.current_step == 1:
            # 验证身体信息
            if not self._validate_step2():
                return
            self._sync_step2_data()
        elif self.current_step == 2:
            # 收集目标、强度、饮食偏好
            self._sync_step3_data()

        self._go_step(self.current_step + 1)

    def _prev_step(self):
        """返回上一步"""
        if self.current_step == 2:
            self._sync_step2_data()
        elif self.current_step == 3:
            self._sync_step3_data()
        self._go_step(self.current_step - 1)

    def _validate_step2(self) -> bool:
        """验证身体信息"""
        try:
            h = float(self.height_var.get().strip())
            w = float(self.weight_var.get().strip())
            a = int(self.age_var.get().strip())
            if h <= 0 or h > 250:
                messagebox.showwarning("输入错误", "请输入合理的身高值 (1-250 cm)")
                return False
            if w <= 0 or w > 300:
                messagebox.showwarning("输入错误", "请输入合理的体重值 (1-300 kg)")
                return False
            if a <= 0 or a > 120:
                messagebox.showwarning("输入错误", "请输入合理的年龄值 (1-120)")
                return False
        except ValueError:
            messagebox.showwarning("输入错误", "身高、体重、年龄必须为有效数字")
            return False
        return True

    def _sync_step2_data(self):
        """同步步骤2数据"""
        self.temp_data["height"] = self.height_var.get().strip()
        self.temp_data["weight"] = self.weight_var.get().strip()
        self.temp_data["age"] = self.age_var.get().strip()
        self.temp_data["gender"] = self.gender_var.get()
        self.temp_data["occupation"] = self.occupation_var.get().strip()
        self.temp_data["activity_level"] = self.activity_var.get()

    def _sync_step3_data(self):
        """同步步骤3数据"""
        self.temp_data["goal"] = self.goal_var.get()
        self.temp_data["intensity_level"] = self.intensity_var.get()
        prefs = self._collect_dietary_prefs()
        self.temp_data["allergies"] = prefs["allergies"]
        self.temp_data["dislikes"] = prefs["dislikes"]

    # ============================================================
    # 完成 & 跳过
    # ============================================================

    def _skip_onboarding(self):
        """跳过引导，直接进入主面板"""
        if messagebox.askyesno("跳过引导", '确定要跳过引导吗？\n您可以稍后在「身体信息」页面补充信息。'):
            self._finish()

    def _complete(self):
        """完成引导，保存所有数据"""
        self._sync_step2_data()
        self._sync_step3_data()

        d = self.temp_data
        try:
            height = float(d["height"])
            weight = float(d["weight"])
            age = int(d["age"])
        except (ValueError, TypeError):
            messagebox.showwarning("数据错误", "请返回步骤2完善必填信息")
            self._go_step(1)
            return

        # 保存身体信息
        ok, msg = self.db.save_body_info(
            user_id=self.user["id"],
            height=height,
            weight=weight,
            age=age,
            gender=d["gender"],
            deficit_level=d["intensity_level"],
            goal=d["goal"],
            occupation=d["occupation"],
            activity_level=d["activity_level"],
            intensity_level=d["intensity_level"],
        )

        if not ok:
            messagebox.showerror("保存失败", msg)
            return

        # 保存饮食偏好
        prefs = {
            "allergies": d["allergies"],
            "dislikes": d["dislikes"],
        }
        self.db.save_dietary_prefs(self.user["id"], prefs)

        # 标记引导完成
        self.db.set_onboarding_completed(self.user["id"])

        self._finish()

    def _finish(self):
        """结束引导，回调通知主程序"""
        self.hide()
        self.on_complete()

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        """显示引导页面"""
        self.frame.pack(fill="both", expand=True)
        self._go_step(0)

    def hide(self):
        """隐藏引导页面"""
        self.frame.pack_forget()
