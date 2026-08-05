"""
健身计划生成器 — 饮食计划页面
展示个性化饮食推荐和热量分配
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.diet_generator import DietGenerator
from engine.exporter import Exporter
from views.scrolled_frame import ScrolledFrame


class DietView:
    """饮食计划页面"""

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.generator = DietGenerator()
        self.exporter = Exporter()
        self.current_diet = None
        self.current_body_info = None
        self._plan_view = None  # 训练计划页面引用，用于联动生成

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def set_plan_view(self, plan_view):
        """设置训练计划页面引用，实现联动生成"""
        self._plan_view = plan_view

    def _build_ui(self):
        """构建UI"""
        # 可滚动容器
        self.scrolled = ScrolledFrame(self.frame)
        self.scrolled.pack(fill="both", expand=True)
        self.content = self.scrolled.inner

        # 生成按钮区域
        top_section = tk.Frame(self.content, bg=Colors.BG_MAIN)
        top_section.pack(fill="x", pady=(0, 20))

        tk.Label(
            top_section,
            text="根据你的身体信息和训练计划生成个性化饮食推荐",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
        ).pack(anchor="w")

        btn_frame = tk.Frame(top_section, bg=Colors.BG_MAIN)
        btn_frame.pack(fill="x", pady=(8, 0))

        self.generate_btn = tk.Button(
            btn_frame,
            text="生 成 饮 食 计 划",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN,
            bg=Colors.GOLD_PRIMARY,
            activeforeground=Colors.BG_MAIN,
            activebackground=Colors.GOLD_ACTIVE,
            relief="flat",
            cursor="hand2",
            padx=30,
            pady=10,
            bd=0,
            command=self._do_generate_diet,
        )
        self.generate_btn.pack(side="left")

        self.export_btn = tk.Button(
            btn_frame,
            text="导出 PDF",
            font=Fonts.SMALL,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_SECONDARY,
            activeforeground=Colors.GOLD_HOVER,
            activebackground=Colors.BG_TERTIARY,
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=10,
            bd=0,
            state="disabled",
            command=self._export_diet,
        )
        self.export_btn.pack(side="left", padx=(10, 0))

        self.status_label = tk.Label(
            btn_frame,
            text="",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
        )
        self.status_label.pack(side="left", padx=15)

        # 饮食展示区
        self.diet_area = tk.Frame(self.content, bg=Colors.BG_MAIN)
        self.diet_area.pack(fill="x")

    # ============================================================
    # 饮食生成
    # ============================================================

    def _get_body_data_for_diet(self):
        """获取用于饮食生成的联合数据"""
        user_id = self.auth.get_current_user_id()
        info = self.auth.db.get_body_info(user_id)

        if not info:
            self._show_placeholder("请先在「身体信息」页面录入你的数据", Colors.WARNING)
            return None

        if not all([info.get("height"), info.get("weight"), info.get("age")]):
            self._show_placeholder("身体信息不完整，请补充身高、体重、年龄", Colors.WARNING)
            return None

        # 饮食偏好
        dietary_prefs = self.auth.db.get_dietary_prefs(user_id)

        # 默认值填充
        body = {
            "height": info["height"],
            "weight": info["weight"],
            "age": info["age"],
            "gender": info.get("gender", "男"),
            "goal": info.get("goal", "减脂"),
            "deficit_level": info.get("deficit_level", "标准"),
            "intensity_level": info.get("intensity_level", info.get("deficit_level", "标准")),
            "occupation": info["occupation"] or "",
            "activity_level": info["activity_level"] or "轻度活动",
            "bmi": info.get("bmi"),
            "bmr": info.get("bmr"),
            "tdee": info.get("tdee"),
            "dietary_prefs": dietary_prefs,
        }

        # 尝试从 plan 提取更准确的宏量指标
        plan_data = self.auth.db.get_latest_plan(user_id)
        if plan_data:
            try:
                import json
                plan = json.loads(plan_data["plan_data"]) if isinstance(plan_data["plan_data"], str) else plan_data["plan_data"]
                overview = plan.get("overview", {})
                body["bmr"] = overview.get("bmr", body["bmr"])
                body["tdee"] = overview.get("tdee", body["tdee"])
                body["target_daily_calories"] = overview.get("target_daily_calories")
                # 确保 intensity_level 与计划一致
                if overview.get("intensity_level"):
                    body["intensity_level"] = overview["intensity_level"]
            except:
                pass

        self.current_body_info = body
        return body

    def _do_generate_diet(self):
        """生成饮食计划"""
        body = self._get_body_data_for_diet()
        if not body:
            return False

        self.generate_btn.config(state="disabled")
        self.status_label.config(text="正在生成饮食计划...", fg=Colors.GOLD_PRIMARY)
        self.frame.update_idletasks()

        try:
            # 根据用户目标动态生成食材权重，使饮食推荐完全不同
            goal = body.get("goal", "减脂")
            deficit_level = body.get("deficit_level", "标准")
            self.generator = DietGenerator()
            self.generator.configure_for_profile(goal, deficit_level)

            diet = self.generator.generate_diet_plan(body)
            self.current_diet = diet
            self.export_btn.config(state="normal")

            # 保存
            user_id = self.auth.get_current_user_id()
            import json as _json
            diet_json = _json.dumps(diet, ensure_ascii=False, default=str)
            self.auth.db.save_diet(user_id, diet_json)

            self.generate_btn.config(state="normal")
            self.status_label.config(text="饮食计划已生成并保存", fg=Colors.SUCCESS)
            self._render_diet(diet)
            return True
        except Exception as e:
            self.generate_btn.config(state="normal")
            self.status_label.config(text=f"生成失败：{e}", fg=Colors.ERROR)
            return False

    def _render_diet(self, diet):
        """渲染饮食计划"""
        for widget in self.diet_area.winfo_children():
            widget.destroy()

        overview = diet["overview"]
        is_muscle_gain = overview.get("goal") == "增肌"

        # 热量概览卡片
        cal_card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        cal_card.pack(fill="x", pady=(0, 15))

        cal_inner = tk.Frame(cal_card, bg=Colors.BG_SECONDARY)
        cal_inner.pack(fill="x", padx=PADDING_LARGE, pady=15)

        tk.Label(cal_inner, text="每日热量 & 宏量分配", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        # 四个指标
        stat_row = tk.Frame(cal_inner, bg=Colors.BG_SECONDARY)
        stat_row.pack(fill="x", pady=(12, 0))

        cols = [
            ("每日热量", f"{overview['target_calories']} kcal",
             overview.get("calorie_intensity", "")),
            ("蛋白质", f"{overview['protein_g']}g",
             f"{overview['protein_kcal']} kcal"),
            ("碳水", f"{overview['carbs_g']}g",
             f"{overview['carbs_kcal']} kcal"),
            ("脂肪", f"{overview['fat_g']}g",
             f"{overview['fat_kcal']} kcal"),
        ]

        for label, val1, val2 in cols:
            col = tk.Frame(stat_row, bg=Colors.BG_SECONDARY)
            col.pack(side="left", padx=(0, 30))
            tk.Label(col, text=label, font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(anchor="w")
            tk.Label(col, text=val1, font=Fonts.BODY_BOLD,
                     fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(anchor="w")
            tk.Label(col, text=val2, font=Fonts.SMALL,
                     fg=Colors.TEXT_DISABLED, bg=Colors.BG_SECONDARY).pack(anchor="w")

        # 宏量比例条
        bar_wrapper = tk.Frame(cal_inner, bg=Colors.BG_SECONDARY)
        bar_wrapper.pack(fill="x", pady=(12, 0))

        bar_frame = tk.Frame(bar_wrapper, bg=Colors.BG_SECONDARY)
        bar_frame.pack(fill="x")
        total_pct = overview["protein_pct"] + overview["carbs_pct"] + overview["fat_pct"]
        if total_pct <= 0:
            total_pct = 100
        p_pct = max(overview["protein_pct"], 2)
        c_pct = max(overview["carbs_pct"], 2)
        f_pct = max(overview["fat_pct"], 2)

        tk.Label(bar_frame, text="", bg="#E74C3C",
                 height=1).pack(side="left", fill="x", expand=True,
                                 padx=(0, int(500 * p_pct / total_pct * 0.01)))
        tk.Label(bar_frame, text="", bg="#F39C12",
                 height=1).pack(side="left", fill="x", expand=True,
                                 padx=(0, int(500 * c_pct / total_pct * 0.01)))
        tk.Label(bar_frame, text="", bg="#3498DB",
                 height=1).pack(side="left", fill="x", expand=True)

        legend = tk.Frame(bar_wrapper, bg=Colors.BG_SECONDARY)
        legend.pack(fill="x", pady=(6, 0))
        tk.Label(legend, text="● 蛋白质  ● 碳水  ● 脂肪", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack()

        # 每日三餐
        meals = diet.get("daily_meals", {})
        meal_order = [
            ("breakfast", "早餐"),
            ("lunch", "午餐"),
            ("dinner", "晚餐"),
            ("snacks", "加餐"),
        ]

        for meal_key, meal_label in meal_order:
            meal_data = meals.get(meal_key)
            if not meal_data:
                continue
            self._render_meal_card(meal_key, meal_label, meal_data, is_muscle_gain)

        # 注意事项
        if diet.get("notes"):
            note_card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
            note_card.pack(fill="x", pady=(10, 5))
            note_inner = tk.Frame(note_card, bg=Colors.BG_SECONDARY)
            note_inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)
            tk.Label(note_inner, text="注意事项", font=Fonts.TITLE_CARD,
                     fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

            for note in diet["notes"]:
                tk.Label(note_inner, text=f"• {note}", font=Fonts.SMALL,
                         fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                         anchor="w", justify="left").pack(fill="x")

        # 为新渲染的内容递归绑定滚轮事件
        self.scrolled.bind_all_mousewheel()

    def _render_meal_card(self, meal_key, meal_label, meal_data, is_muscle_gain=False):
        """渲染一餐的卡片"""
        card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 8))

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 标题 + 热量
        header = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        header.pack(fill="x")

        tk.Label(header, text=meal_label, font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(side="left")

        calorie_text = f"{meal_data['calories']} kcal"
        if is_muscle_gain and meal_data.get("protein"):
            calorie_text += f"  |  蛋白 {meal_data['protein']}g"
        tk.Label(header, text=calorie_text, font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="right")

        # 食材
        foods = meal_data.get("foods", [])

        if is_muscle_gain:
            self._render_muscle_foods(inner, foods, meal_key)
        else:
            for food in foods:
                self._render_food_item(inner, food)

    def _render_food_item(self, parent, food):
        """渲染单个食材项"""
        row = tk.Frame(parent, bg=Colors.BG_TERTIARY)
        row.pack(fill="x", pady=1)

        dot_label = tk.Label(row, text=" ●", font=Fonts.BODY_BOLD,
                             fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY)
        dot_label.pack(side="left")

        tk.Label(row, text=food.get("name", ""), font=Fonts.BODY,
                 fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY, width=12, anchor="w",
                 pady=5).pack(side="left")

        tk.Label(row, text=food.get("amount", ""), font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY).pack(side="left", padx=5)

        tk.Label(row, text=food.get("calories", ""), font=Fonts.SMALL,
                 fg=Colors.GOLD_ACTIVE, bg=Colors.BG_TERTIARY).pack(side="right", padx=5)

        tk.Label(row, text=food.get("note", ""), font=Fonts.SMALL,
                 fg=Colors.TEXT_DISABLED, bg=Colors.BG_TERTIARY).pack(side="right", padx=5)

    def _render_muscle_foods(self, parent, foods, meal_key):
        """增肌模式：核心食材 + 替换选项"""
        for food in foods:
            row = tk.Frame(parent, bg=Colors.BG_TERTIARY)
            row.pack(fill="x", pady=1)

            dot_label = tk.Label(row, text=" ●", font=Fonts.BODY_BOLD,
                                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY)
            dot_label.pack(side="left")

            tk.Label(row, text=food.get("name", ""), font=Fonts.BODY,
                     fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY, width=12, anchor="w",
                     pady=5).pack(side="left")

            tk.Label(row, text=food.get("amount", ""), font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY).pack(side="left", padx=5)

            protein = food.get("protein", "")
            if protein:
                tk.Label(row, text=f"蛋白 {protein}g", font=Fonts.SMALL,
                         fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY).pack(side="left", padx=5)

            tk.Label(row, text=food.get("calories", ""), font=Fonts.SMALL,
                     fg=Colors.GOLD_ACTIVE, bg=Colors.BG_TERTIARY).pack(side="right", padx=5)

            tk.Label(row, text=food.get("note", ""), font=Fonts.SMALL,
                     fg=Colors.TEXT_DISABLED, bg=Colors.BG_TERTIARY).pack(side="right", padx=5)

    def _show_placeholder(self, msg, color=Colors.TEXT_SECONDARY):
        for widget in self.diet_area.winfo_children():
            widget.destroy()
        tk.Label(self.diet_area, text=msg, font=Fonts.BODY,
                 fg=color, bg=Colors.BG_MAIN).pack(pady=40)

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        self.frame.pack(fill="both", expand=True)
        user_id = self.auth.get_current_user_id()
        latest = self.auth.db.get_latest_diet(user_id)
        if latest:
            import json as _json
            diet = _json.loads(latest["diet_data"]) if isinstance(latest["diet_data"], str) else latest["diet_data"]
            self.current_diet = diet
            self.export_btn.config(state="normal")
            self.status_label.config(text=f"最近饮食计划: {latest['created_at']}", fg=Colors.TEXT_SECONDARY)
            self._render_diet(diet)
        else:
            self._show_placeholder("尚未生成饮食计划，请先生成训练计划（将自动联动生成饮食）"
                                   "或点击上方按钮单独生成")

    # ============================================================
    # 导出
    # ============================================================

    def _export_diet(self):
        if not self.current_diet:
            messagebox.showwarning("提示", "请先生成饮食计划")
            return

        user_id = self.auth.get_current_user_id()
        body_info = self.auth.db.get_body_info(user_id) or {}

        success, result = self.exporter.export_diet_pdf(
            self.current_diet, body_info, parent_window=self.frame.winfo_toplevel()
        )
        if success:
            self.status_label.config(text=f"已导出: {os.path.basename(result)}", fg=Colors.SUCCESS)
        else:
            if result != "已取消":
                messagebox.showerror("导出失败", result)

    def hide(self):
        self.frame.pack_forget()
