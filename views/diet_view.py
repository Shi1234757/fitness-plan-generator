"""
健身计划生成器 — 饮食推荐页面
展示每日三餐具体食谱安排
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.diet_generator import DietGenerator
from engine.plan_generator import PlanGenerator
from engine.exporter import Exporter


class DietView:
    """饮食推荐页面"""

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.diet_gen = DietGenerator()
        self.exporter = Exporter()
        self.current_diet = None
        self._plan_view = None  # 训练计划页面引用，用于联动生成

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def set_plan_view(self, plan_view):
        """设置训练计划页面引用，实现联动生成"""
        self._plan_view = plan_view

    def _on_mousewheel(self, event):
        """Canvas 鼠标滚轮滚动"""
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _bind_mousewheel_recursive(self, widget):
        """递归绑定鼠标滚轮事件到组件及其所有子组件"""
        widget.bind("<MouseWheel>", self._on_mousewheel)
        for child in widget.winfo_children():
            self._bind_mousewheel_recursive(child)

    def _build_ui(self):
        """构建UI"""
        # 滚动区域
        self.canvas = tk.Canvas(self.frame, bg=Colors.BG_MAIN, highlightthickness=0)
        scrollbar = tk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg=Colors.BG_MAIN)

        self.scroll_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 鼠标滚轮滚动支持 — 递归绑定到所有子组件
        self._bind_mousewheel_recursive(self.frame)

        # 内容区
        self.content = tk.Frame(self.scroll_frame, bg=Colors.BG_MAIN)
        self.content.pack(fill="x", padx=30, pady=20)

        # 生成按钮
        top_section = tk.Frame(self.content, bg=Colors.BG_MAIN)
        top_section.pack(fill="x", pady=(0, 20))

        self.subtitle_label = tk.Label(
            top_section,
            text="根据你的身体数据生成每日减脂塑形食谱",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
        )
        self.subtitle_label.pack(anchor="w")

        btn_frame = tk.Frame(top_section, bg=Colors.BG_MAIN)
        btn_frame.pack(fill="x", pady=(8, 0))

        self.generate_btn = tk.Button(
            btn_frame,
            text="生 成 饮 食 推 荐",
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
            command=self._generate_diet,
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

        # 展示区
        self.diet_area = tk.Frame(self.content, bg=Colors.BG_MAIN)
        self.diet_area.pack(fill="x")

    # ============================================================
    # 生成食谱
    # ============================================================

    def _generate_diet(self):
        """生成饮食推荐（按钮点击回调，同时联动生成训练计划）"""
        success = self._do_generate_diet()

        # 联动：自动生成训练计划
        if success and self._plan_view:
            self.status_label.config(text="食谱已生成，正在联动生成训练计划...", fg=Colors.GOLD_PRIMARY)
            self.frame.update_idletasks()
            self._plan_view._do_generate_plan()
            self.status_label.config(
                text=f"目标: {self.current_diet.get('target_calories', '-')} kcal/天 | "
                     f"食谱均值: {self.current_diet.get('average_calories', '-')} kcal | "
                     f"训练计划已联动生成",
                fg=Colors.SUCCESS,
            )

    def _do_generate_diet(self):
        """纯生成逻辑（供按钮点击和训练计划页面联动调用）"""
        user_id = self.auth.get_current_user_id()
        info = self.auth.db.get_body_info(user_id)

        if not info or not all([info.get("height"), info.get("weight"), info.get("age")]):
            self._show_placeholder("请先在「身体信息」页面填写完整数据", Colors.WARNING)
            return False

        self.generate_btn.config(state="disabled")
        self.status_label.config(text="正在生成食谱...", fg=Colors.GOLD_PRIMARY)
        self.frame.update_idletasks()

        goal = info.get("goal", "减脂")
        goal_text_map = {"减脂": "减脂塑形", "增肌": "增肌增重", "维持": "维持体态"}
        self.subtitle_label.config(
            text=f"根据你的身体数据生成每日{goal_text_map.get(goal, '减脂塑形')}食谱"
        )

        # 计算 TDEE 获取目标热量（传入 goal + intensity_level）
        intensity_level = info.get("intensity_level", info.get("deficit_level", "标准"))
        tdee_data = PlanGenerator.calculate_tdee(
            info["weight"], info["height"], info["age"],
            info.get("gender", "男"),
            info.get("activity_level", "轻度活动"),
            info.get("deficit_level", "标准"),
            info.get("goal", "减脂"),
            intensity_level=intensity_level,
        )
        target_cal = tdee_data["target_calories"]

        # 生成一周食谱（传入性别和强度档位，用于差异化）
        self.current_diet = self.diet_gen.generate_weekly_diet(
            target_cal, info.get("gender", "男"),
            goal=info.get("goal", "减脂"),
            intensity_level=intensity_level,
        )
        self.export_btn.config(state="normal")

        # 保存到数据库
        diet_json = json.dumps(self.current_diet, ensure_ascii=False)
        self.auth.db.save_diet(user_id, diet_json)

        self.generate_btn.config(state="normal")
        self.status_label.config(
            text=f"目标: {target_cal} kcal/天 | 食谱均值: {self.current_diet['average_calories']} kcal",
            fg=Colors.SUCCESS,
        )
        self._render_diet(self.current_diet)
        return True

    def _render_diet(self, diet):
        """渲染食谱"""
        for widget in self.diet_area.winfo_children():
            widget.destroy()

        # 营养目标卡片
        macros_card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        macros_card.pack(fill="x", pady=(0, 15))

        macros_inner = tk.Frame(macros_card, bg=Colors.BG_SECONDARY)
        macros_inner.pack(fill="x", padx=PADDING_LARGE, pady=12)

        tk.Label(macros_inner, text="每日营养目标", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        macros = diet["macros"]
        macros_row = tk.Frame(macros_inner, bg=Colors.BG_SECONDARY)
        macros_row.pack(fill="x", pady=(6, 0))

        for label, value in [("蛋白质", macros["protein"]), ("碳水", macros["carbs"]), ("脂肪", macros["fat"])]:
            item = tk.Frame(macros_row, bg=Colors.BG_SECONDARY)
            item.pack(side="left", padx=(0, 40))
            tk.Label(item, text=label, font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                     bg=Colors.BG_SECONDARY).pack()
            tk.Label(item, text=value, font=Fonts.BODY_BOLD, fg=Colors.GOLD_PRIMARY,
                     bg=Colors.BG_SECONDARY).pack()

        # 小贴士
        tk.Label(macros_inner, text=f"小贴士：{diet.get('tips', '')}", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                 anchor="w", wraplength=600).pack(fill="x", pady=(8, 0))

        # 每日食谱
        for day_diet in diet["daily_diets"]:
            self._render_day_diet(day_diet)

        # 为新渲染的内容递归绑定滚轮事件
        self._bind_mousewheel_recursive(self.diet_area)

    def _render_day_diet(self, day_diet):
        """渲染单日食谱"""
        card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 8))

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 标题
        header = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        header.pack(fill="x")

        tk.Label(header, text=f"[{day_diet['day']}]  约 {day_diet['day_total']} kcal",
                 font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY,
                 bg=Colors.BG_SECONDARY).pack(side="left")

        # 三餐
        meal_colors = {"breakfast": "#E8C56D", "lunch": "#D4A843", "dinner": "#B8922E"}
        meal_labels = {"breakfast": "早餐", "lunch": "午餐", "dinner": "晚餐"}

        for meal_key in ["breakfast", "lunch", "dinner"]:
            meal = day_diet["meals"].get(meal_key, {})
            color = meal_colors.get(meal_key, Colors.GOLD_PRIMARY)

            meal_frame = tk.Frame(inner, bg=Colors.BG_TERTIARY)
            meal_frame.pack(fill="x", pady=(6, 0))

            # 餐次标签
            tag = tk.Frame(meal_frame, bg=color, width=60, height=36)
            tag.pack(side="left")
            tag.pack_propagate(False)
            tk.Label(tag, text=meal_labels[meal_key], font=Fonts.BODY_BOLD,
                     fg=Colors.BG_MAIN, bg=color).pack(expand=True)

            tk.Label(meal_frame, text=f" {meal.get('name', '')}",
                     font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY,
                     bg=Colors.BG_TERTIARY).pack(side="left", padx=10)

            tk.Label(meal_frame, text=f"{meal.get('total_calories', 0)} kcal",
                     font=Fonts.SMALL, fg=Colors.GOLD_PRIMARY,
                     bg=Colors.BG_TERTIARY).pack(side="right", padx=15)

            # 食材明细
            foods_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
            foods_frame.pack(fill="x", padx=(65, 0), pady=(2, 0))

            for item in meal.get("items", []):
                food_line = tk.Frame(foods_frame, bg=Colors.BG_SECONDARY)
                food_line.pack(fill="x")

                tk.Label(food_line, text=f"• {item['food']}",
                         font=Fonts.SMALL, fg=Colors.TEXT_PRIMARY,
                         bg=Colors.BG_SECONDARY, anchor="w", width=22).pack(side="left")

                tk.Label(food_line, text=f"{item['portion']}",
                         font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                         bg=Colors.BG_SECONDARY).pack(side="left", padx=(0, 15))

                tk.Label(food_line, text=f"{item['calories']} kcal",
                         font=Fonts.SMALL, fg=Colors.GOLD_ACTIVE,
                         bg=Colors.BG_SECONDARY).pack(side="left")

    def _show_placeholder(self, msg, color=Colors.TEXT_SECONDARY):
        """显示占位"""
        for widget in self.diet_area.winfo_children():
            widget.destroy()
        tk.Label(self.diet_area, text=msg, font=Fonts.BODY,
                 fg=color, bg=Colors.BG_MAIN).pack(pady=40)

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        self.frame.pack(fill="both", expand=True)
        # 尝试加载最新食谱
        user_id = self.auth.get_current_user_id()
        latest = self.auth.db.get_latest_diet(user_id)
        if latest:
            self.current_diet = json.loads(latest["diet_data"])
            self.export_btn.config(state="normal")
            target_cal = self.current_diet.get("target_calories", "-")
            avg_cal = self.current_diet.get("average_calories", "-")
            self.status_label.config(
                text=f"目标: {target_cal} kcal/天 | 食谱均值: {avg_cal} kcal",
                fg=Colors.SUCCESS,
            )
            self._render_diet(self.current_diet)
        elif not self.current_diet:
            self._show_placeholder("点击上方按钮生成你的专属饮食食谱！")

    # ============================================================
    # 导出
    # ============================================================

    def _export_diet(self):
        """导出饮食方案为 PDF"""
        if not self.current_diet:
            messagebox.showwarning("提示", "请先生成饮食方案")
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
