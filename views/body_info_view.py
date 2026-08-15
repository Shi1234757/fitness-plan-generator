"""
健身计划生成器 — 身体信息录入页面（四步向导式）
Step 1: 基础信息 → Step 2: 训练目标 → Step 3: 强度选择 → Step 4: 饮食偏好
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL,
    ACTIVITY_LEVELS, GOAL_LEVELS, INTENSITY_LEVELS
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


class BodyInfoView:
    """四步向导式身体信息录入页面"""

    STEP_LABELS = ["基础信息", "训练目标", "强度选择", "饮食偏好"]

    def __init__(self, parent, db, user, on_save):
        self.parent = parent
        self.db = db
        self.user = user
        self.on_save = on_save
        self.current_step = 0  # 0=基础信息, 1=训练目标, 2=强度选择, 3=饮食偏好

        # 临时数据存储
        self.temp_data = {
            "height": "",
            "weight": "",
            "age": "",
            "gender": "男",
            "occupation": "",
            "activity_level": "久坐不动",
            "goal": "减脂",
            "intensity_level": "标准",
        }

        # 饮食偏好复选框变量
        self.allergy_vars = {}
        self.dislike_vars = {}

        # 从数据库加载已有饮食偏好
        self._load_dietary_prefs()

        # 构建界面
        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)

        # 可滚动容器
        self.scrolled = ScrolledFrame(self.frame)
        self.scrolled.pack(fill="both", expand=True)
        self.content = self.scrolled.inner

        self._build_ui()

    # ============================================================
    # 主界面框架
    # ============================================================

    def _build_ui(self):
        """构建整体布局"""
        # 标题
        title_frame = tk.Frame(self.content, bg=Colors.BG_MAIN)
        title_frame.pack(fill="x", padx=PADDING_LARGE, pady=(PADDING_LARGE, PADDING_SMALL))
        tk.Label(
            title_frame,
            text="身体信息录入",
            font=Fonts.TITLE_PAGE,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_MAIN,
        ).pack(anchor="w")

        # 步骤指示器
        self.indicator_canvas = tk.Canvas(
            self.content,
            bg=Colors.BG_MAIN,
            height=80,
            highlightthickness=0,
        )
        self.indicator_canvas.pack(fill="x", padx=PADDING_LARGE)
        self.indicator_canvas.bind("<Configure>", self.on_resize)

        # 分隔线
        tk.Frame(self.content, bg=Colors.BORDER, height=1).pack(fill="x", padx=PADDING_LARGE)

        # 内容区域（使用 Card 容器）
        self.content_container = tk.Frame(self.content, bg=Colors.BG_MAIN)
        self.content_container.pack(fill="both", expand=True, padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 创建每个步骤的内容
        self._build_step1()
        self._build_step2()
        self._build_step3()
        self._build_step4()

        # 导航按钮
        self._build_navigation()

        # 加载已有数据并渲染初始状态
        self._load()
        self._go_step(0)

    # ============================================================
    # 步骤指示器
    # ============================================================

    def _draw_step_indicator(self):
        """在 Canvas 上绘制步骤指示器（4步）"""
        self.indicator_canvas.delete("all")
        w = self.indicator_canvas.winfo_width()
        if w < 100:
            w = 700

        h = 60
        cx = [w * 0.13, w * 0.38, w * 0.63, w * 0.88]
        cy = 28
        r = 18
        line_y = cy

        for i in range(4):
            # 连接线
            if i < 3:
                self.indicator_canvas.create_line(
                    cx[i] + r + 6, line_y, cx[i + 1] - r - 6, line_y,
                    fill=Colors.GOLD_PRIMARY if i < self.current_step else Colors.BORDER_LIGHT,
                    width=3,
                )

            # 圆圈
            if i < self.current_step:
                fill_color = Colors.SUCCESS
                text_color = "#FFFFFF"
            elif i == self.current_step:
                fill_color = Colors.GOLD_PRIMARY
                text_color = "#1A1A1A"
            else:
                fill_color = Colors.BG_TERTIARY
                text_color = Colors.TEXT_DISABLED

            self.indicator_canvas.create_oval(
                cx[i] - r, cy - r, cx[i] + r, cy + r,
                fill=fill_color,
                outline="",
            )

            # 步骤编号或对勾
            if i < self.current_step:
                self.indicator_canvas.create_text(
                    cx[i], cy, text="✓", fill=text_color,
                    font=("Microsoft YaHei", 14, "bold"),
                )
            else:
                self.indicator_canvas.create_text(
                    cx[i], cy, text=str(i + 1), fill=text_color,
                    font=("Microsoft YaHei", 14, "bold"),
                )

            # 步骤名称
            label_color = Colors.GOLD_PRIMARY if i <= self.current_step else Colors.TEXT_DISABLED
            self.indicator_canvas.create_text(
                cx[i], cy + r + 16, text=self.STEP_LABELS[i],
                fill=label_color,
                font=Fonts.SMALL,
            )

    # ============================================================
    # Step 1: 基础信息
    # ============================================================

    def _build_step1(self):
        """构建步骤1 — 基础信息表单"""
        step = tk.Frame(self.content_container, bg=Colors.BG_SECONDARY)
        self.step1_frame = step

        # 卡片容器
        inner = tk.Frame(step, bg=Colors.BG_SECONDARY)
        inner.pack(fill="both", expand=True, padx=PADDING_LARGE * 1.5, pady=PADDING_LARGE)

        # 标题
        tk.Label(
            inner, text="请填写您的基本信息",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_LARGE))

        # 第一行：身高 + 体重 + 年龄
        row1 = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        row1.pack(fill="x", pady=(0, PADDING_MEDIUM))

        self._make_field(row1, "身高 (cm)", "height", 0)
        self._make_field(row1, "体重 (kg)", "weight", 1)
        self._make_field(row1, "年龄", "age", 2)

        # 第二行：性别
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
                command=lambda: self._on_field_change("gender", self.gender_var.get()),
            ).pack(side="left", padx=(0, 20))

        # 第三行：职业
        row3 = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        row3.pack(fill="x", pady=(0, PADDING_LARGE))

        tk.Label(
            row3, text="职业", font=Fonts.BODY,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY, width=10, anchor="w",
        ).pack(side="left", padx=(0, PADDING_SMALL))

        self.occupation_var = tk.StringVar()
        self.occupation_entry = tk.Entry(
            row3, textvariable=self.occupation_var, font=Fonts.BODY,
            bg=Colors.BG_TERTIARY, fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=Colors.BORDER_LIGHT,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        self.occupation_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.occupation_entry.bind("<KeyRelease>", lambda e: self._on_field_change("occupation", self.occupation_var.get()))

        # 第四行：运动量
        tk.Label(
            inner, text="近期运动量", font=Fonts.BODY_BOLD,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_SMALL))

        self.activity_var = tk.StringVar(value="久坐不动")
        self.activity_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        self.activity_frame.pack(fill="x")

        for label, desc in ACTIVITY_LEVELS:
            rb_frame = tk.Frame(self.activity_frame, bg=Colors.BG_SECONDARY)
            rb_frame.pack(anchor="w", pady=2)

            tk.Radiobutton(
                rb_frame, text=label, variable=self.activity_var, value=label,
                font=Fonts.BODY_BOLD, fg=Colors.GOLD_PRIMARY,
                bg=Colors.BG_SECONDARY, selectcolor=Colors.BG_SECONDARY,
                activebackground=Colors.BG_SECONDARY,
                activeforeground=Colors.GOLD_PRIMARY,
                command=lambda v=label: self._on_field_change("activity_level", v),
            ).pack(side="left")

            tk.Label(
                rb_frame, text=f"— {desc}", font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
            ).pack(side="left", padx=(4, 0))

    def _make_field(self, parent, label_text, field_key, col):
        """创建标签+输入框字段"""
        container = tk.Frame(parent, bg=Colors.BG_SECONDARY)
        container.pack(side="left", expand=True, fill="x", padx=(0 if col == 0 else PADDING_MEDIUM, 0))

        tk.Label(
            container, text=label_text, font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w")

        var = tk.StringVar(value=self.temp_data.get(field_key, ""))
        setattr(self, f"{field_key}_var", var)

        entry = tk.Entry(
            container, textvariable=var, font=Fonts.BODY,
            bg=Colors.BG_TERTIARY, fg=Colors.TEXT_PRIMARY,
            insertbackground=Colors.GOLD_PRIMARY,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=Colors.BORDER_LIGHT,
            highlightcolor=Colors.GOLD_PRIMARY,
        )
        entry.pack(fill="x", ipady=6, pady=(2, 0))
        entry.bind("<KeyRelease>", lambda e, k=field_key, v=var: self._on_field_change(k, v.get()))
        setattr(self, f"{field_key}_entry", entry)

    def _on_field_change(self, key, value):
        """字段值变化时同步到 temp_data"""
        self.temp_data[key] = value

    # ============================================================
    # Step 2: 训练目标选择
    # ============================================================

    def _build_step2(self):
        """构建步骤2 — 训练目标卡片选择"""
        step = tk.Frame(self.content_container, bg=Colors.BG_SECONDARY)
        self.step2_frame = step

        inner = tk.Frame(step, bg=Colors.BG_SECONDARY)
        inner.pack(fill="both", expand=True, padx=PADDING_LARGE * 1.5, pady=PADDING_LARGE)

        tk.Label(
            inner, text="请选择您的训练目标",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", pady=(0, PADDING_LARGE))

        cards_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        cards_frame.pack(fill="both", expand=True)

        self.goal_var = tk.StringVar(value="减脂")
        self.goal_cards = []

        goals = [
            ("减脂", "🏃", "减少体脂，保持肌肉\n热量缺口 + 高有氧训练"),
            ("增肌", "💪", "增加肌肉量，练就强壮体型\n热量盈余 + 高蛋白 + 大重量力量训练"),
            ("维持", "⚖️", "保持当前体型与体重\n热量平衡 + 均衡训练"),
        ]

        for i, (goal, icon, desc) in enumerate(goals):
            card = tk.Frame(
                cards_frame, bg=Colors.BG_TERTIARY,
                highlightthickness=2,
                highlightbackground=Colors.BORDER_LIGHT,
                cursor="hand2",
            )
            card.pack(side="left", expand=True, fill="both", padx=(0 if i == 0 else PADDING_MEDIUM, 0 if i == 2 else PADDING_MEDIUM), pady=PADDING_MEDIUM)

            card_inner = tk.Frame(card, bg=Colors.BG_TERTIARY)
            card_inner.pack(fill="both", expand=True, padx=PADDING_LARGE, pady=PADDING_LARGE)

            tk.Label(
                card_inner, text=icon, font=("Microsoft YaHei", 36),
                fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
            ).pack(pady=(10, 8))

            tk.Label(
                card_inner, text=goal, font=Fonts.TITLE_CARD,
                fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY,
            ).pack()

            tk.Label(
                card_inner, text=desc, font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY,
                justify="left",
            ).pack(pady=(8, 10), anchor="w")

            # 选中标记
            check = tk.Label(
                card_inner, text="", font=("Microsoft YaHei", 16, "bold"),
                fg=Colors.SUCCESS, bg=Colors.BG_TERTIARY,
            )
            check.pack()

            # 绑定点击事件
            card.bind("<Button-1>", lambda e, g=goal: self._select_goal(g))
            card_inner.bind("<Button-1>", lambda e, g=goal: self._select_goal(g))
            for child in card_inner.winfo_children():
                child.bind("<Button-1>", lambda e, g=goal: self._select_goal(g))

            card_data = {"frame": card, "check": check, "goal": goal}
            self.goal_cards.append(card_data)

        # 初始化选中状态
        self._update_goal_cards()

    def _select_goal(self, goal):
        """选择训练目标"""
        self.goal_var.set(goal)
        self.temp_data["goal"] = goal
        self._update_goal_cards()
        # 刷新步骤3的内容（会尽量保留当前有效档位）
        self._refresh_step3()

    def _update_goal_cards(self):
        """更新目标卡片的选中状态"""
        selected = self.goal_var.get()
        for cd in self.goal_cards:
            is_selected = cd["goal"] == selected
            color = Colors.GOLD_PRIMARY if is_selected else Colors.BORDER_LIGHT
            cd["frame"].configure(highlightbackground=color)
            if is_selected:
                bg = Colors.BG_TERTIARY
                cd["check"].configure(text="✓ 已选择", fg=Colors.SUCCESS, bg=bg)
            else:
                cd["check"].configure(text="", bg=Colors.BG_TERTIARY)

    # ============================================================
    # Step 3: 强度选择
    # ============================================================

    def _build_step3(self):
        """构建步骤3 — 强度档位选择"""
        step = tk.Frame(self.content_container, bg=Colors.BG_SECONDARY)
        self.step3_frame = step

        self.intensity_var = tk.StringVar(value="标准")
        self.intensity_cards = []

        # 描述标签
        self.step3_title = tk.Label(
            step, text="", font=Fonts.TITLE_CARD,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        )
        self.step3_title.pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(PADDING_LARGE, PADDING_SMALL))

        self.step3_subtitle = tk.Label(
            step, text="", font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
        )
        self.step3_subtitle.pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(0, PADDING_LARGE))

        # 卡片容器
        self.intensity_cards_frame = tk.Frame(step, bg=Colors.BG_SECONDARY)
        self.intensity_cards_frame.pack(fill="both", expand=True, padx=PADDING_LARGE * 1.5, pady=(0, PADDING_LARGE))

    def _refresh_step3(self):
        """根据当前目标刷新步骤3的强度选项"""
        goal = self.temp_data.get("goal", "减脂")

        # 清空旧卡片
        for widget in self.intensity_cards_frame.winfo_children():
            widget.destroy()
        self.intensity_cards = []

        # 更新标题
        self.step3_title.configure(text=f"选择「{goal}」的强度档位")
        if goal == "减脂":
            self.step3_subtitle.configure(text="不同档位对应不同的热量缺口大小，请根据自身情况选择")
        elif goal == "增肌":
            self.step3_subtitle.configure(text="不同档位对应不同的热量盈余大小，选择增肌速度")
        else:
            self.step3_subtitle.configure(text="不同档位对应不同的训练强度水平")

        # 获取该目标下的强度选项
        levels = INTENSITY_LEVELS.get(goal, INTENSITY_LEVELS["减脂"])
        level_labels = [label for label, _ in levels]

        # 尽量保留用户已选档位；若当前档位对新目标不可用，则回退到默认
        current = self.intensity_var.get()
        if current and current in level_labels:
            self.temp_data["intensity_level"] = current
        else:
            self.intensity_var.set("标准")
            self.temp_data["intensity_level"] = "标准"

        for i, (label, desc) in enumerate(levels):
            card = tk.Frame(
                self.intensity_cards_frame, bg=Colors.BG_TERTIARY,
                highlightthickness=2,
                highlightbackground=Colors.BORDER_LIGHT,
                cursor="hand2",
            )
            card.pack(side="left", expand=True, fill="both",
                       padx=(0 if i == 0 else PADDING_MEDIUM, 0 if i == 2 else PADDING_MEDIUM),
                       pady=PADDING_MEDIUM)

            card_inner = tk.Frame(card, bg=Colors.BG_TERTIARY)
            card_inner.pack(fill="both", expand=True, padx=PADDING_LARGE, pady=PADDING_LARGE)

            tk.Label(
                card_inner, text=label, font=Fonts.TITLE_CARD,
                fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY,
            ).pack(pady=(10, 8))

            tk.Label(
                card_inner, text=desc, font=Fonts.SMALL,
                fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY,
                wraplength=250, justify="left",
            ).pack(pady=(0, 10))

            check = tk.Label(
                card_inner, text="", font=("Microsoft YaHei", 16, "bold"),
                fg=Colors.SUCCESS, bg=Colors.BG_TERTIARY,
            )
            check.pack()

            # 绑定点击
            card.bind("<Button-1>", lambda e, lb=label: self._select_intensity(lb))
            card_inner.bind("<Button-1>", lambda e, lb=label: self._select_intensity(lb))
            for child in card_inner.winfo_children():
                child.bind("<Button-1>", lambda e, lb=label: self._select_intensity(lb))

            self.intensity_cards.append({"frame": card, "check": check, "label": label})

        self._update_intensity_cards()

        # 重新绑定滚轮事件到新创建的强度卡片
        self.scrolled.bind_all_mousewheel()

    def _select_intensity(self, level):
        """选择强度档位"""
        self.intensity_var.set(level)
        self.temp_data["intensity_level"] = level
        self._update_intensity_cards()

    def _update_intensity_cards(self):
        """更新强度卡片的选中状态"""
        selected = self.intensity_var.get()
        for cd in self.intensity_cards:
            is_selected = cd["label"] == selected
            color = Colors.GOLD_PRIMARY if is_selected else Colors.BORDER_LIGHT
            cd["frame"].configure(highlightbackground=color)
            if is_selected:
                cd["check"].configure(text="✓ 已选择", fg=Colors.SUCCESS, bg=Colors.BG_TERTIARY)
            else:
                cd["check"].configure(text="", bg=Colors.BG_TERTIARY)

    # ============================================================
    # Step 4: 饮食偏好
    # ============================================================

    def _build_step4(self):
        """构建步骤4 — 饮食偏好（过敏源 / 忌口）"""
        step = tk.Frame(self.content_container, bg=Colors.BG_SECONDARY)
        self.step4_frame = step

        # 标题
        tk.Label(
            step, text="饮食偏好设置",
            font=Fonts.TITLE_CARD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(PADDING_LARGE, PADDING_SMALL))

        tk.Label(
            step, text="选择后，饮食计划将自动排除含该成分的套餐（可多选）",
            font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(0, PADDING_LARGE))

        # 过敏源区域
        tk.Label(
            step, text="⚠ 过敏源", font=Fonts.BODY_BOLD,
            fg=Colors.WARNING, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(0, PADDING_SMALL))

        self.allergy_check_frame = tk.Frame(step, bg=Colors.BG_SECONDARY)
        self.allergy_check_frame.pack(fill="x", padx=PADDING_LARGE * 1.5, pady=(0, PADDING_MEDIUM))

        for item in ALLERGY_OPTIONS:
            var = tk.BooleanVar(value=False)
            self.allergy_vars[item] = var
        self._render_checkboxes(self.allergy_check_frame, ALLERGY_OPTIONS, self.allergy_vars, 4)

        # 忌口区域
        tk.Label(
            step, text="🚫 忌口 / 不喜欢",
            font=Fonts.BODY_BOLD, fg=Colors.WARNING, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w", padx=PADDING_LARGE * 1.5, pady=(PADDING_LARGE, PADDING_SMALL))

        self.dislike_check_frame = tk.Frame(step, bg=Colors.BG_SECONDARY)
        self.dislike_check_frame.pack(fill="x", padx=PADDING_LARGE * 1.5, pady=(0, PADDING_MEDIUM))

        for item in DISLIKE_OPTIONS:
            var = tk.BooleanVar(value=False)
            self.dislike_vars[item] = var
        self._render_checkboxes(self.dislike_check_frame, DISLIKE_OPTIONS, self.dislike_vars, 4)

    def _refresh_step4(self):
        """刷新步骤4 — 从已保存偏好恢复勾选状态"""
        # 无操作，加载时已从 DB 恢复
        pass

    def _load_dietary_prefs(self):
        """从数据库加载已有饮食偏好，恢复勾选状态"""
        prefs = self.db.get_dietary_prefs(self.user["id"])
        allergies = prefs.get("allergies", [])
        dislikes = prefs.get("dislikes", [])

        for item in ALLERGY_OPTIONS:
            if item in allergies and item in self.allergy_vars:
                self.allergy_vars[item].set(True)

        for item in DISLIKE_OPTIONS:
            if item in dislikes and item in self.dislike_vars:
                self.dislike_vars[item].set(True)

    def _collect_dietary_prefs(self):
        """收集当前勾选的饮食偏好"""
        allergies = [k for k, v in self.allergy_vars.items() if v.get()]
        dislikes = [k for k, v in self.dislike_vars.items() if v.get()]
        return {"allergies": allergies, "dislikes": dislikes}

    def _render_checkboxes(self, parent, options, var_dict, cols):
        """渲染多选复选框网格"""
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
            cb.grid(row=row, column=col, sticky="w", padx=5, pady=2)

    # ============================================================
    # 导航按钮
    # ============================================================

    def _build_navigation(self):
        """构建底部导航按钮"""
        nav_frame = tk.Frame(self.content, bg=Colors.BG_MAIN)
        nav_frame.pack(fill="x", padx=PADDING_LARGE, pady=(PADDING_SMALL, PADDING_LARGE))

        # 分隔线
        tk.Frame(self.content, bg=Colors.BORDER, height=1).pack(fill="x", padx=PADDING_LARGE)

        # 上一步按钮（左侧）
        self.prev_btn = tk.Button(
            nav_frame, text="← 上一步", command=self._prev_step,
            font=Fonts.BODY, fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_TERTIARY, activebackground=Colors.BORDER_LIGHT,
            activeforeground=Colors.TEXT_PRIMARY,
            relief="flat", bd=0, padx=24, pady=10,
            cursor="hand2",
        )
        self.prev_btn.pack(side="left")

        # 提示文字（中间）
        self.step_hint = tk.Label(
            nav_frame, text="", font=Fonts.SMALL,
            fg=Colors.TEXT_DISABLED, bg=Colors.BG_MAIN,
        )
        self.step_hint.pack(side="left", padx=PADDING_LARGE)

        # 下一步/保存按钮（右侧）
        self.next_btn = tk.Button(
            nav_frame, text="下一步 →", command=self._next_step,
            font=Fonts.BUTTON, fg="#1A1A1A",
            bg=Colors.GOLD_PRIMARY, activebackground=Colors.GOLD_HOVER,
            activeforeground="#1A1A1A",
            relief="flat", bd=0, padx=24, pady=10,
            cursor="hand2",
        )
        self.next_btn.pack(side="right")

        # 为所有子组件递归绑定滚轮事件
        self.scrolled.bind_all_mousewheel()

    # ============================================================
    # 步骤导航逻辑
    # ============================================================

    def _go_step(self, step_idx):
        """跳转到指定步骤（0-3）"""
        self.current_step = step_idx

        # 隐藏所有步骤
        for f in [self.step1_frame, self.step2_frame, self.step3_frame, self.step4_frame]:
            f.pack_forget()

        # 显示当前步骤
        steps = [self.step1_frame, self.step2_frame, self.step3_frame, self.step4_frame]
        steps[step_idx].pack(fill="both", expand=True)

        # 特殊处理：步骤3需刷新强度内容，步骤4需刷新饮食偏好
        if step_idx == 2:
            self._refresh_step3()
        elif step_idx == 3:
            self._refresh_step4()

        # 更新导航按钮
        self.prev_btn.pack_forget()
        if step_idx > 0:
            self.prev_btn.pack(side="left")

        if step_idx < 3:
            self.next_btn.configure(text="下一步 →", command=self._next_step)
            self.step_hint.configure(text=f"步骤 {step_idx + 1}/4")
        else:
            self.next_btn.configure(text="✓ 保存信息", command=self._save)
            self.step_hint.configure(text="最后一步，确认无误后提交")

        # 刷新步骤指示器
        self.indicator_canvas.after(50, self._draw_step_indicator)

    def _next_step(self):
        """进入下一步"""
        if self.current_step == 0:
            # 验证步骤1
            if not self._validate_step1():
                return
            # 同步表单数据
            self._sync_form_data()
        elif self.current_step == 1:
            # 同步目标选择
            self.temp_data["goal"] = self.goal_var.get()

        self._go_step(self.current_step + 1)

    def _prev_step(self):
        """返回上一步"""
        if self.current_step == 1:
            self._sync_form_data()
        elif self.current_step == 2:
            self.temp_data["goal"] = self.goal_var.get()

        self._go_step(self.current_step - 1)

        self._go_step(self.current_step - 1)

    def _sync_form_data(self):
        """将步骤1表单数据同步到 temp_data"""
        self.temp_data["height"] = self.height_var.get()
        self.temp_data["weight"] = self.weight_var.get()
        self.temp_data["age"] = self.age_var.get()
        self.temp_data["gender"] = self.gender_var.get()
        self.temp_data["occupation"] = self.occupation_var.get()
        self.temp_data["activity_level"] = self.activity_var.get()

    def _validate_step1(self) -> bool:
        """验证步骤1必填字段"""
        try:
            height = float(self.height_var.get().strip())
            weight = float(self.weight_var.get().strip())
            age = int(self.age_var.get().strip())

            if height <= 0 or height > 250:
                messagebox.showwarning("输入错误", "请输入合理的身高值 (1-250 cm)")
                return False
            if weight <= 0 or weight > 300:
                messagebox.showwarning("输入错误", "请输入合理的体重值 (1-300 kg)")
                return False
            if age <= 0 or age > 120:
                messagebox.showwarning("输入错误", "请输入合理的年龄值 (1-120)")
                return False
        except ValueError:
            messagebox.showwarning("输入错误", "身高、体重、年龄必须为有效数字")
            return False
        return True

    # ============================================================
    # 保存与加载
    # ============================================================

    def _save(self):
        """提交所有信息并保存"""
        self._sync_form_data()
        self.temp_data["goal"] = self.goal_var.get()
        self.temp_data["intensity_level"] = self.intensity_var.get()

        d = self.temp_data
        try:
            height = float(d["height"])
            weight = float(d["weight"])
            age = int(d["age"])
        except (ValueError, TypeError):
            messagebox.showwarning("数据错误", "请返回步骤1完善必填信息")
            self._go_step(0)
            return

        ok, msg = self.db.save_body_info(
            user_id=self.user["id"],
            height=height,
            weight=weight,
            age=age,
            gender=d["gender"],
            deficit_level=d["intensity_level"],  # 向后兼容
            goal=d["goal"],
            occupation=d["occupation"],
            activity_level=d["activity_level"],
            intensity_level=d["intensity_level"],
        )

        if not ok:
            messagebox.showerror("保存失败", msg)
            return

        # 自动记录当天体重历史（供体重曲线图与历史记录页使用）
        from datetime import date
        self.db.add_weight_log(
            user_id=self.user["id"],
            weight=weight,
            recorded_at=date.today().isoformat(),
            note="身体信息更新",
        )

        # 保存饮食偏好
        prefs = self._collect_dietary_prefs()
        self.db.save_dietary_prefs(self.user["id"], prefs)

        messagebox.showinfo("保存成功", "身体信息与饮食偏好已更新")
        self.on_save()

    def _load(self):
        """从数据库加载已有数据"""
        info = self.db.get_body_info(self.user["id"])
        if info:
            self.temp_data["height"] = str(info.get("height", ""))
            self.temp_data["weight"] = str(info.get("weight", ""))
            self.temp_data["age"] = str(info.get("age", ""))
            self.temp_data["gender"] = info.get("gender", "男")
            self.temp_data["occupation"] = info.get("occupation", "")
            self.temp_data["activity_level"] = info.get("activity_level", "久坐不动")
            self.temp_data["goal"] = info.get("goal", "减脂")
            self.temp_data["intensity_level"] = info.get("intensity_level", info.get("deficit_level", "标准"))

            # 同步到表单变量
            self.height_var.set(self.temp_data["height"])
            self.weight_var.set(self.temp_data["weight"])
            self.age_var.set(self.temp_data["age"])
            self.gender_var.set(self.temp_data["gender"])
            self.occupation_var.set(self.temp_data["occupation"])
            self.activity_var.set(self.temp_data["activity_level"])
            self.goal_var.set(self.temp_data["goal"])
            self.intensity_var.set(self.temp_data["intensity_level"])

            self._update_goal_cards()
            self._refresh_step3()

    # ============================================================
    # 窗口大小变化时重绘指示器
    # ============================================================

    def on_resize(self, event=None):
        """窗口尺寸变化时重绘步骤指示器"""
        self.indicator_canvas.after(50, self._draw_step_indicator)

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        """显示身体信息录入页面"""
        self.frame.pack(fill="both", expand=True)

    def hide(self):
        """隐藏身体信息录入页面"""
        self.frame.pack_forget()
