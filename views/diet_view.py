"""
健身计划生成器 — 饮食计划页面
展示个性化饮食推荐和热量分配
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import math
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.diet_generator import DietGenerator
from engine.exporter import Exporter
from engine.llm_adapter import LLMAdapter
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
        self.selected_day_index = 0  # 当前选中的日期 tab：0=周一..6=周日
        self.current_week_monday = None  # 本周一的 datetime.date
        self._week_complete_shown = False  # 防止重复弹窗
        self._pending_new_week = False   # 身体信息更新后触发新周
        self._main_view = None           # MainView 引用，用于页面导航
        self._diet_confirmed = False     # 饮食是否已确认（审核模式）
        self._review_bar_frame = None    # 审核栏引用
        self._use_llm_diet_var = None    # LLM 开关变量
        self._use_llm_diet = False       # 是否使用 LLM 智能调整
        self._llm_diet = LLMAdapter()    # LLM 适配器实例

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def set_plan_view(self, plan_view):
        """设置训练计划页面引用，实现联动生成"""
        self._plan_view = plan_view

    def set_main_view(self, main_view):
        """设置 MainView 引用，用于页面导航"""
        self._main_view = main_view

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
            command=self._on_generate_diet_click,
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

    def _on_generate_diet_click(self):
        """手动点击生成按钮：重置到本周一，然后生成"""
        self.current_week_monday = None  # 让 _render_diet 自己算本周一
        self.selected_day_index = 0
        self._week_complete_shown = False
        self._diet_confirmed = False
        self._do_generate_diet()

    # ============================================================
    # 饮食审核栏 + LLM 反馈
    # ============================================================

    def _render_diet_review_bar(self):
        """在饮食计划顶部渲染审核/确认栏"""
        if self._review_bar_frame and self._review_bar_frame.winfo_exists():
            self._review_bar_frame.destroy()
        self._review_bar_frame = None

        if self._diet_confirmed:
            return

        bar = tk.Frame(self.diet_area, bg="#FFF8E1", highlightbackground=Colors.GOLD_PRIMARY,
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))

        inner = tk.Frame(bar, bg="#FFF8E1")
        inner.pack(fill="x", padx=16, pady=12)

        hint_row = tk.Frame(inner, bg="#FFF8E1")
        hint_row.pack(fill="x")

        tk.Label(hint_row, text="饮食审核中",
                 font=("Microsoft YaHei", 14, "bold"),
                 fg=Colors.GOLD_PRIMARY, bg="#FFF8E1").pack(side="left")
        tk.Label(hint_row, text=" — 你可以提出修改建议，确认后再开始打卡",
                 font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg="#FFF8E1").pack(side="left")

        # AI 智能调整开关（始终显示，未配置时给出引导）
        self._llm_diet = LLMAdapter(db=self.auth.db)
        ai_row = tk.Frame(inner, bg="#FFF8E1")
        ai_row.pack(fill="x", pady=(6, 0))

        if self._llm_diet.enabled:
            self._use_llm_diet_var = tk.BooleanVar(value=True)
            self._use_llm_diet = True
            tk.Checkbutton(
                ai_row,
                text="💡 AI 智能调整（已启用 LLM，可理解自然语言需求）",
                variable=self._use_llm_diet_var,
                font=Fonts.SMALL,
                fg="#5D4037",
                bg="#FFF8E1",
                selectcolor="#FFF8E1",
                activeforeground=Colors.GOLD_PRIMARY,
                activebackground="#FFF8E1",
                command=lambda: setattr(self, '_use_llm_diet', self._use_llm_diet_var.get()),
            ).pack(side="left")
        else:
            tk.Label(
                ai_row,
                text="⚠️ 未配置 LLM，复杂自然语言需求（如“周三晚餐换成沙县鸡腿饭”）无法理解。",
                font=Fonts.SMALL,
                fg=Colors.ERROR,
                bg="#FFF8E1",
            ).pack(side="left")
            tk.Button(
                ai_row,
                text="去设置配置",
                font=Fonts.SMALL,
                fg=Colors.BG_MAIN,
                bg=Colors.GOLD_PRIMARY,
                activebackground=Colors.GOLD_ACTIVE,
                relief="flat", bd=0, cursor="hand2",
                padx=10, pady=2,
                command=self._go_to_settings,
            ).pack(side="left", padx=(10, 0))

        # 反馈输入行
        input_row = tk.Frame(inner, bg="#FFF8E1")
        input_row.pack(fill="x", pady=(10, 8))

        self.diet_feedback_entry = tk.Entry(
            input_row, font=Fonts.SMALL,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_MAIN,
            relief="solid", bd=1,
        )
        self.diet_feedback_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.diet_feedback_entry.bind("<Return>", lambda e: self._regenerate_diet_with_feedback())
        placeholder = "例：周三晚餐换成沙县鸡腿饭 / 午餐加点牛肉 / 今天吃素食"
        self.diet_feedback_entry.insert(0, placeholder)
        self.diet_feedback_entry.bind("<FocusIn>", self._clear_diet_fb_placeholder)
        self.diet_feedback_entry.bind("<FocusOut>", self._restore_diet_fb_placeholder)

        tk.Button(
            input_row, text="根据建议重新生成",
            font=Fonts.SMALL,
            fg=Colors.BG_MAIN, bg="#FF9800",
            activebackground="#F57C00",
            relief="flat", bd=0, cursor="hand2",
            padx=14, pady=5,
            command=self._regenerate_diet_with_feedback,
        ).pack(side="left", padx=(10, 0))

        # 快捷建议行（纯新增）：点击自动填入反馈输入框
        chip_row = tk.Frame(inner, bg="#FFF8E1")
        chip_row.pack(fill="x", pady=(0, 8))

        tk.Label(chip_row, text="💡 快捷建议：", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg="#FFF8E1").pack(side="left")
        suggestions = {
            "加牛肉": "午餐加点牛肉，补充蛋白质",
            "换成鸡胸": "把部分红肉换成鸡胸肉",
            "今天吃素食": "今天吃素食，全天不要肉类",
            "少油少盐": "少油少盐，清淡一些",
        }
        for label, value in suggestions.items():
            tk.Button(
                chip_row, text=label,
                font=Fonts.SMALL,
                fg="#92400E",
                bg="#FFFBEB",
                activebackground="#FDE68A",
                relief="solid", bd=1,
                highlightbackground="#FCD34D",
                cursor="hand2",
                padx=10, pady=2,
                command=lambda v=value: self._fill_diet_feedback(v),
            ).pack(side="left", padx=(4, 0))

        # 确认按钮
        btn_row = tk.Frame(inner, bg="#FFF8E1")
        btn_row.pack(fill="x")

        tk.Button(
            btn_row, text="确认使用此饮食计划，开始打卡",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN, bg=Colors.SUCCESS,
            activebackground="#388E3C",
            relief="flat", bd=0, cursor="hand2",
            padx=20, pady=8,
            command=self._confirm_diet,
        ).pack(side="left")

        self._review_bar_frame = bar

    def _fill_diet_feedback(self, text):
        """快捷建议：将建议文案填入反馈输入框（纯新增）"""
        self._clear_diet_fb_placeholder()
        self.diet_feedback_entry.delete(0, "end")
        self.diet_feedback_entry.insert(0, text)
        self.diet_feedback_entry.config(fg=Colors.TEXT_PRIMARY)
        self.diet_feedback_entry.focus_set()

    def _clear_diet_fb_placeholder(self, event=None):
        placeholder = "例：周三晚餐换成沙县鸡腿饭 / 午餐加点牛肉 / 今天吃素食"
        if self.diet_feedback_entry.get() == placeholder:
            self.diet_feedback_entry.delete(0, "end")
            self.diet_feedback_entry.config(fg=Colors.TEXT_PRIMARY)

    def _restore_diet_fb_placeholder(self, event=None):
        placeholder = "例：周三晚餐换成沙县鸡腿饭 / 午餐加点牛肉 / 今天吃素食"
        if not self.diet_feedback_entry.get().strip():
            self.diet_feedback_entry.insert(0, placeholder)
            self.diet_feedback_entry.config(fg=Colors.TEXT_SECONDARY)

    def _go_to_settings(self):
        """跳转到设置页"""
        if self._main_view:
            try:
                self._main_view._switch_page("settings")
            except Exception:
                pass

    def _regenerate_diet_with_feedback(self):
        """根据用户反馈重新生成饮食计划"""
        placeholder = "例：周三晚餐换成沙县鸡腿饭 / 午餐加点牛肉 / 今天吃素食"
        feedback = self.diet_feedback_entry.get().strip()
        if not feedback or feedback == placeholder:
            messagebox.showwarning("提示", "请先输入你的修改建议")
            return

        body = self.current_body_info
        if not body:
            body = self._get_body_data_for_diet()
        if not body:
            return

        self.generate_btn.config(state="disabled")
        self.status_label.config(text="正在根据你的建议重新生成...", fg=Colors.GOLD_PRIMARY)
        self.frame.update_idletasks()

        # 判断使用 LLM 还是本地重新生成
        use_llm = self._use_llm_diet and self._llm_diet.enabled
        diet = None

        if use_llm:
            self.status_label.config(text="AI 思考中...", fg=Colors.GOLD_PRIMARY)
            self.frame.update_idletasks()
            diet = self._regenerate_diet_via_llm(body, feedback)

        if diet is None:
            if use_llm:
                self.status_label.config(text="AI 调整失败，使用本地重新生成", fg=Colors.WARNING)
                self.frame.update_idletasks()
            # 本地重新生成（重新随机 + 基础反馈匹配）
            try:
                goal = body.get("goal", "减脂")
                deficit_level = body.get("deficit_level", "标准")
                self.generator = DietGenerator()
                self.generator.configure_for_profile(goal, deficit_level)
                diet = self.generator.generate_diet_plan(body)
                # 应用简单关键词替换
                diet = self._apply_diet_keyword_feedback(diet, feedback)
            except Exception:
                diet = None

        if diet is None:
            self.generate_btn.config(state="normal")
            self.status_label.config(text="重新生成失败", fg=Colors.ERROR)
            return

        self.current_diet = diet
        self.export_btn.config(state="normal")

        user_id = self.auth.get_current_user_id()
        import json as _json
        diet_json = _json.dumps(diet, ensure_ascii=False, default=str)
        self.auth.db.save_diet(user_id, diet_json)

        self.generate_btn.config(state="normal")
        self._diet_confirmed = False
        self._render_diet(diet)
        self.status_label.config(text="已根据建议重新生成，请再次审核", fg=Colors.GOLD_PRIMARY)

    def _regenerate_diet_via_llm(self, body: dict, feedback: str):
        """通过 LLM 重新生成饮食计划"""
        import json
        current = self.current_diet or {}
        weekly = current.get("weekly_diets", [])
        overview = current.get("overview", {})

        # 构建当前饮食摘要
        week_summary = []
        for i, day in enumerate(weekly[:7]):
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            meals = day.get("meals", {})
            day_info = {"weekday": weekdays[i] if i < 7 else f"Day{i+1}"}
            for mk, mv in meals.items():
                foods = [{"name": f.get("name", ""), "amount": f.get("amount", ""),
                          "calories": f.get("calories", "")} for f in mv.get("foods", [])]
                day_info[mk] = {"calories": mv.get("calories", 0), "foods": foods}
            week_summary.append(day_info)

        system_prompt = (
            "你是一位专业营养师。用户提供了当前饮食计划和修改建议，"
            "你需要返回调整后的7天饮食计划JSON。\n\n"
            "规则：\n"
            "- 格式与给定结构严格一致\n"
            "- 每天包含4餐: breakfast(早餐), lunch(午餐), dinner(晚餐), snacks(加餐)\n"
            "- 每餐包含: calories(热量kcal), foods[] 数组\n"
            "- 每个food包含: name(菜名), amount(份量), calories(热量)\n"
            "- 替换菜名时，给出合理的热量估算\n"
            "- 保持每日总热量与原计划接近\n"
            "- 只返回 JSON，不要其他文字"
        )

        json_format_example = '{"weekly_diets": [{"meals": {...}}, ...]}'
        user_prompt = (
            f"用户目标热量：{overview.get('target_calories', '2000')} kcal/天\n"
            f"目标：{overview.get('goal', '减脂')}\n\n"
            f"当前饮食计划（7天）：\n{json.dumps(week_summary, ensure_ascii=False, indent=2)}\n\n"
            f"用户反馈：{feedback}\n\n"
            f"请返回调整后的7天饮食计划JSON。格式：{json_format_example}"
        )

        ok, content = self._llm_diet.call(system_prompt, user_prompt, temperature=0.7)
        if not ok:
            return None

        parsed = LLMAdapter.extract_json(content)
        if not parsed:
            return None

        # 提取 weekly_diets
        new_weekly = parsed.get("weekly_diets", []) if isinstance(parsed, dict) else []
        if isinstance(parsed, list):
            new_weekly = parsed

        if not new_weekly or len(new_weekly) == 0:
            return None

        new_diet = dict(current)
        new_diet["weekly_diets"] = new_weekly[:7]
        return new_diet

    def _apply_diet_keyword_feedback(self, diet: dict, feedback: str) -> dict:
        """本地关键词匹配：替换指定餐食"""
        import copy
        diet = copy.deepcopy(diet)
        weekly = diet.get("weekly_diets", [])
        if not weekly:
            return diet

        # "某天某餐换某物"
        weekdays = {"周一": 0, "周二": 1, "周三": 2, "周四": 3, "周五": 4, "周六": 5, "周日": 6}
        meal_keys = {"早餐": "breakfast", "午餐": "lunch", "晚餐": "dinner", "加餐": "snacks"}

        for day_name, day_idx in weekdays.items():
            if day_name not in feedback:
                continue
            for meal_name, meal_key in meal_keys.items():
                if meal_name not in feedback:
                    continue
                # 尝试提取替换目标
                import re
                replace_patterns = [
                    rf"换(?:成|为|了)?(.+?)(?:[，。\s]|$)",
                    rf"换成(.+?)(?:[，。\s]|$)",
                    rf"改成(.+?)(?:[，。\s]|$)",
                ]
                new_food_name = None
                for pat in replace_patterns:
                    m = re.search(pat, feedback)
                    if m:
                        new_food_name = m.group(1).strip()
                        break

                if new_food_name and day_idx < len(weekly):
                    meals = weekly[day_idx].get("meals", {})
                    target_meal = meals.get(meal_key)
                    if target_meal and target_meal.get("foods"):
                        old_food = target_meal["foods"][0]
                        old_cal = str(old_food.get("calories", ""))
                        target_meal["foods"] = [{
                            "name": new_food_name,
                            "amount": "1 份",
                            "calories": old_cal,
                            "note": f"根据你的偏好替换：{new_food_name}",
                        }]
                return diet

        return diet

    def _confirm_diet(self):
        """确认饮食计划生效"""
        self._diet_confirmed = True
        if self._review_bar_frame and self._review_bar_frame.winfo_exists():
            self._review_bar_frame.destroy()
        self._review_bar_frame = None
        self.status_label.config(text="饮食计划已确认，开始打卡吧！", fg=Colors.SUCCESS)
        if self.current_diet:
            self._render_diet(self.current_diet)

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
            self.status_label.config(text="饮食计划已生成 — 请审核确认后开始打卡", fg=Colors.GOLD_PRIMARY)
            self._diet_confirmed = False  # 进入审核模式
            self._render_diet(diet)
            return True
        except Exception as e:
            self.generate_btn.config(state="normal")
            self.status_label.config(text=f"生成失败：{e}", fg=Colors.ERROR)
            return False

    def _render_diet(self, diet):
        """渲染饮食计划（带日期选择器 + 每餐打卡）"""
        for widget in self.diet_area.winfo_children():
            widget.destroy()

        # 审核栏（未确认时显示）
        self._render_diet_review_bar()

        overview = diet["overview"]
        is_muscle_gain = overview.get("goal") == "增肌"
        user_id = self.auth.get_current_user_id()

        # 计算本周一日期（仅首次设置，后续由 _start_new_week / 按钮控制）
        if self.current_week_monday is None:
            today = date.today()
            self.current_week_monday = today - timedelta(days=today.weekday())

        # 确保 selected_day_index 在有效范围
        if self.selected_day_index < 0 or self.selected_day_index > 6:
            self.selected_day_index = today.weekday()

        # --- 热量概览卡片 ---
        cal_card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        cal_card.pack(fill="x", pady=(0, 10))

        cal_inner = tk.Frame(cal_card, bg=Colors.BG_SECONDARY)
        cal_inner.pack(fill="x", padx=PADDING_LARGE, pady=15)

        tk.Label(cal_inner, text="每日热量 & 宏量分配", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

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

        # --- 每日热量摄入曲线图 ---
        self._render_calorie_chart(user_id, float(overview["target_calories"]))

        # --- 本周饮食统计条 ---
        self._render_weekly_stats_bar(user_id)

        # --- 本周饮食日历网格 (7 天) ---
        self._render_diet_calendar_grid(user_id)

        # --- 7 天日期 Tab 选择器 ---
        self._render_date_tabs(user_id)

        # --- 当天选中日的餐食 ---
        selected_date = (self.current_week_monday + timedelta(days=self.selected_day_index)).isoformat()
        weekly = diet.get("weekly_diets", [])
        if weekly and self.selected_day_index < len(weekly):
            day_plan = weekly[self.selected_day_index]
            day_meals = day_plan.get("meals", {})
        else:
            # 向后兼容：没有 weekly_diets 时用 daily_meals
            day_meals = diet.get("daily_meals", {})

        meal_order = [
            ("breakfast", "早餐"),
            ("lunch", "午餐"),
            ("dinner", "晚餐"),
            ("snacks", "加餐"),
        ]

        for meal_key, meal_label in meal_order:
            meal_data = day_meals.get(meal_key)
            if not meal_data:
                continue
            self._render_meal_card(meal_key, meal_label, meal_data,
                                   is_muscle_gain, selected_date, user_id)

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

        self.scrolled.bind_all_mousewheel()

    def _render_calorie_chart(self, user_id: int, target_calories: float):
        """渲染每日热量摄入曲线图（本周 7 天，Canvas 手绘，含目标热量参考线）"""
        card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 10))

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=15)

        # 标题
        title_row = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        title_row.pack(fill="x")
        tk.Label(title_row, text="每日热量摄入曲线", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(side="left")
        tk.Label(title_row, text=f"目标 {target_calories:.0f} kcal/天", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="right")

        # 本周 7 天数据
        monday = self.current_week_monday or (date.today() - timedelta(days=date.today().weekday()))
        days = [monday + timedelta(days=i) for i in range(7)]
        day_strs = [d.isoformat() for d in days]
        logs = self.auth.db.get_calorie_logs_in_range(user_id, day_strs[0], day_strs[-1])
        log_map = {log["date_str"]: log["calories"] for log in logs}
        values = [log_map.get(s, 0.0) for s in day_strs]

        # Canvas 手绘折线图
        canvas_w = 640
        canvas_h = 230
        canvas = tk.Canvas(inner, width=canvas_w, height=canvas_h,
                           bg=Colors.BG_SECONDARY, highlightthickness=0)
        canvas.pack(fill="x", pady=(10, 0))

        margin_l, margin_r, margin_t, margin_b = 52, 16, 26, 34
        plot_w = canvas_w - margin_l - margin_r
        plot_h = canvas_h - margin_t - margin_b

        # Y 轴范围（目标热量上方留白，最低 0）
        max_val = max(values + [target_calories]) * 1.15
        if max_val <= 0:
            max_val = target_calories or 1000
        hi = max_val
        lo = 0.0

        # 目标热量参考线
        if target_calories > 0:
            y_target = margin_t + plot_h * (1 - (target_calories - lo) / (hi - lo))
            canvas.create_line(margin_l, y_target, canvas_w - margin_r, y_target,
                               fill="#E74C3C", dash=(4, 4))
            canvas.create_text(canvas_w - margin_r - 4, y_target - 8,
                               text=f"目标 {target_calories:.0f}",
                               font=("Microsoft YaHei", 8),
                               fill="#E74C3C", anchor="e")

        # 横向网格线 + Y 轴刻度
        grid_rows = 4
        for i in range(grid_rows + 1):
            ratio = i / grid_rows
            y = margin_t + plot_h * ratio
            val = hi - (hi - lo) * ratio
            canvas.create_line(margin_l, y, canvas_w - margin_r, y,
                               fill=Colors.BG_TERTIARY, dash=(2, 3))
            canvas.create_text(margin_l - 8, y, text=f"{val:.0f}",
                               font=("Microsoft YaHei", 8),
                               fill=Colors.TEXT_SECONDARY, anchor="e")

        # 折线 + 数据点 + 底部日期标签
        weekday_names = ["一", "二", "三", "四", "五", "六", "日"]
        points = []
        for i, (day_obj, val) in enumerate(zip(days, values)):
            x = margin_l + plot_w * (i / 6)
            y = margin_t + plot_h * (1 - (val - lo) / (hi - lo))
            points.append((x, y, val, day_obj))

        for i in range(1, 7):
            canvas.create_line(points[i - 1][0], points[i - 1][1],
                               points[i][0], points[i][1],
                               fill=Colors.GOLD_PRIMARY, width=2, smooth=True)

        for i, (x, y, val, day_obj) in enumerate(points):
            if val > 0:
                canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                                   fill=Colors.GOLD_PRIMARY, outline=Colors.BG_MAIN)
                canvas.create_text(x, y - 12, text=f"{val:.0f}",
                                   font=("Microsoft YaHei", 8),
                                   fill=Colors.TEXT_PRIMARY)
            else:
                canvas.create_oval(x - 3, y - 3, x + 3, y + 3,
                                   fill=Colors.TEXT_DISABLED, outline=Colors.BG_MAIN)
            canvas.create_text(x, canvas_h - 14,
                               text=f"周{weekday_names[day_obj.weekday()]}\n{day_obj.month}/{day_obj.day}",
                               font=("Microsoft YaHei", 8),
                               fill=Colors.TEXT_SECONDARY)

        # 空数据提示
        if not any(values):
            canvas.create_text(margin_l + plot_w / 2, margin_t + plot_h / 2,
                               text="暂无打卡记录\n打卡任意一餐后，曲线将展示每日热量摄入",
                               font=("Microsoft YaHei", 10),
                               fill=Colors.TEXT_DISABLED)

    def _get_week_monday_str(self) -> str:
        """获取本周一的 ISO 日期字符串"""
        if self.current_week_monday:
            return self.current_week_monday.isoformat()
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        return monday.isoformat()

    def _get_week_sunday_str(self) -> str:
        """获取本周日的 ISO 日期字符串"""
        if self.current_week_monday:
            return (self.current_week_monday + timedelta(days=6)).isoformat()
        today = date.today()
        sunday = today - timedelta(days=today.weekday()) + timedelta(days=6)
        return sunday.isoformat()

    def _render_weekly_stats_bar(self, user_id):
        """渲染本周饮食完成度统计条"""
        if not user_id:
            return

        monday_str = self._get_week_monday_str()
        sunday_str = self._get_week_sunday_str()

        try:
            stats = self.auth.db.get_weekly_diet_stats(user_id, monday_str, sunday_str)
        except Exception:
            return

        completed = stats.get("completed_days", 0)
        total = stats.get("total_days", 7)
        pct = stats.get("completion_pct", 0)

        stats_bar = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        stats_bar.pack(fill="x", pady=(0, 10))

        stats_inner = tk.Frame(stats_bar, bg=Colors.BG_SECONDARY)
        stats_inner.pack(fill="x", padx=PADDING_LARGE, pady=10)

        emoji = "🥗"
        tk.Label(stats_inner, text=f"{emoji} 本周饮食达成", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="left")

        tk.Label(stats_inner, text=f"{completed}/{total} 天", font=Fonts.BODY_BOLD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(side="left", padx=5)

        tk.Label(stats_inner, text=f"· {pct}%", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="left")

        # 进度条
        bar_bg = tk.Frame(stats_inner, bg=Colors.BG_TERTIARY, height=6)
        bar_bg.pack(side="right", fill="x", expand=True, padx=(10, 0))
        bar_bg.pack_propagate(False)

        if pct > 0:
            bar_fg = tk.Frame(bar_bg, bg=Colors.GOLD_PRIMARY, height=6)
            bar_fg.place(relheight=1.0, relwidth=pct / 100.0)

    def _render_diet_calendar_grid(self, user_id):
        """渲染 7 天饮食日历网格 — 每天一格，每餐打卡填 1/3"""
        if not self.current_week_monday:
            return

        today = date.today()
        today_str = today.isoformat()

        # 容器
        container = tk.Frame(self.diet_area, bg=Colors.BG_MAIN)
        container.pack(fill="x", pady=(0, 5))

        tk.Label(container, text="本 周 饮 食 日 历",
                 font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY,
                 bg=Colors.BG_MAIN).pack(anchor="w", pady=(0, 8))

        # 星期表头
        header_row = tk.Frame(container, bg=Colors.BG_MAIN)
        header_row.pack(fill="x")

        cell_width = 130
        for d in ["一", "二", "三", "四", "五", "六", "日"]:
            hdr = tk.Frame(header_row, width=cell_width, height=26, bg=Colors.BG_TERTIARY)
            hdr.pack(side="left", padx=1, pady=1)
            hdr.pack_propagate(False)
            tk.Label(hdr, text=f"周{d}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY).pack(expand=True)

        # 7 天格子行
        grid_row = tk.Frame(container, bg=Colors.BG_MAIN)
        grid_row.pack(fill="x")

        for day_index in range(7):
            day_date = self.current_week_monday + timedelta(days=day_index)
            date_str = day_date.isoformat()
            is_today = (date_str == today_str)
            is_selected = (day_index == self.selected_day_index)

            # 查询当天打卡状态
            completed = 0
            try:
                day_checks = self.auth.db.get_diet_checkins(user_id, date_str)
                main_meals = {"breakfast", "lunch", "dinner"}
                completed = sum(1 for m in main_meals if day_checks.get(m, False))
            except Exception:
                pass

            # 格子样式
            if completed == 3:
                cell_bg = "#1B5E20"      # 深绿色 — 全天完成
            elif completed > 0:
                cell_bg = Colors.BG_SECONDARY  # 部分完成
            else:
                cell_bg = Colors.BG_SECONDARY  # 未开始

            if is_today:
                border_color = Colors.GOLD_PRIMARY
                border_width = 2
            elif completed == 3:
                border_color = "#2ECC71"
                border_width = 1
            elif is_selected:
                border_color = Colors.GOLD_PRIMARY
                border_width = 2
            else:
                border_color = Colors.BG_TERTIARY
                border_width = 1

            cell = tk.Frame(grid_row, width=cell_width, height=90,
                            bg=cell_bg, highlightbackground=border_color,
                            highlightthickness=border_width)
            cell.pack(side="left", padx=1, pady=1)
            cell.pack_propagate(False)

            # 底部渐进填充（0 < completed < 3 时）
            if 0 < completed < 3:
                ratio = completed / 3.0
                fill = tk.Frame(cell, bg="#2ECC71")
                fill.place(relx=0, rely=1.0 - ratio, relwidth=1.0, relheight=ratio)

            # 日期数字
            if completed == 3:
                date_fg = "#FFFFFF"
                date_bg = "#1B5E20"
            elif is_today:
                date_fg = Colors.GOLD_PRIMARY
                date_bg = cell_bg
            else:
                date_fg = Colors.TEXT_PRIMARY
                date_bg = cell_bg

            date_display = f"{day_date.month}/{day_date.day}"
            date_lbl = tk.Label(cell, text=date_display,
                                font=("Microsoft YaHei", 12, "bold"),
                                fg=date_fg, bg=date_bg, anchor="nw")
            date_lbl.place(x=4, y=2)

            # 全天完成 ✓
            if completed == 3:
                tk.Label(cell, text="✓", font=("Microsoft YaHei", 16, "bold"),
                         fg="#2ECC71", bg="#1B5E20").place(relx=0.95, y=2, anchor="ne")

            # 餐进度文字
            if completed < 3:
                meal_text = f"{completed}/3 餐"
                meal_fg = Colors.TEXT_SECONDARY if completed == 0 else Colors.GOLD_PRIMARY
            else:
                meal_text = "已完成"
                meal_fg = "#2ECC71"

            meal_lbl = tk.Label(cell, text=meal_text,
                                font=("Microsoft YaHei", 8),
                                fg=meal_fg, bg=cell_bg)
            meal_lbl.place(x=4, rely=0.95, anchor="sw")

            # 今天标记
            if is_today:
                tk.Label(cell, text="今天", font=("Microsoft YaHei", 7),
                         fg=Colors.GOLD_PRIMARY, bg=cell_bg).place(relx=0.95, rely=0.95, anchor="se")

            # 透明点击按钮 — 选中该天
            click_btn = tk.Button(
                cell, text="",
                font=("Microsoft YaHei", 1),
                bg=cell_bg, activebackground=cell_bg,
                relief="flat", bd=0, cursor="hand2",
                command=lambda idx=day_index: self._on_day_tab_click(idx),
            )
            click_btn.place(relwidth=1, relheight=1)

    def _render_date_tabs(self, user_id):
        """渲染 7 天日期选择器 Tab 栏"""
        tab_bar = tk.Frame(self.diet_area, bg=Colors.BG_MAIN)
        tab_bar.pack(fill="x", pady=(0, 12))

        day_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        today = date.today()
        today_index = today.weekday()  # 0=周一

        # 获取本周每日打卡状态
        checkin_states = {}
        if user_id and self.current_week_monday:
            try:
                for i in range(7):
                    ds = (self.current_week_monday + timedelta(days=i)).isoformat()
                    day_checks = self.auth.db.get_diet_checkins(user_id, ds)
                    main_meals = {"breakfast", "lunch", "dinner"}
                    completed = sum(1 for m in main_meals if day_checks.get(m, False))
                    checkin_states[i] = completed == 3
            except Exception:
                pass

        for i, name in enumerate(day_names):
            # 计算日期
            tab_date = self.current_week_monday + timedelta(days=i)
            date_label = f"{tab_date.month}/{tab_date.day}"

            is_selected = (i == self.selected_day_index)
            is_today = (i == today_index)
            is_full = checkin_states.get(i, False)

            if is_selected:
                bg = Colors.GOLD_PRIMARY
                fg = Colors.BG_MAIN
            elif is_full:
                bg = "#2ECC71"
                fg = Colors.BG_MAIN
            else:
                bg = Colors.BG_SECONDARY
                fg = Colors.TEXT_PRIMARY

            tab_frame = tk.Frame(tab_bar, bg=bg)
            # 今日有金边框
            if is_today and not is_selected:
                tab_frame.configure(bg=Colors.GOLD_PRIMARY)

            tab_frame.pack(side="left", fill="x", expand=True, padx=1)

            # 内部背景
            inner_bg = bg if not (is_today and not is_selected) else Colors.BG_SECONDARY
            inner = tk.Frame(tab_frame, bg=inner_bg)
            inner.pack(fill="both", expand=True, padx=1, pady=1)

            date_text = name
            if is_today:
                date_text = f"{name} 今天"
            if is_full:
                date_text = f"{name} ✓"

            btn = tk.Label(
                inner,
                text=f"{date_text}\n{date_label}",
                font=Fonts.SMALL,
                fg=fg if is_selected else Colors.TEXT_PRIMARY if not is_full else Colors.BG_MAIN,
                bg=inner_bg,
                justify="center",
                cursor="hand2",
                pady=4,
            )
            btn.pack(fill="both", expand=True)
            btn.bind("<Button-1>", lambda e, idx=i: self._on_day_tab_click(idx))

    def _on_day_tab_click(self, day_index: int):
        """日期 tab 点击"""
        self.selected_day_index = day_index
        if self.current_diet:
            self._render_diet(self.current_diet)

    def _handle_diet_checkin(self, meal_key: str, date_str: str, user_id: int):
        """处理饮食打卡"""
        # 审核模式：未确认计划前不允许打卡
        if not self._diet_confirmed:
            messagebox.showinfo("饮食审核中", "请先确认使用此饮食计划后，再开始打卡。\n\n你可以在上方提出修改建议，或直接点击「确认使用此饮食计划」。")
            return

        checkin_ok = False
        try:
            success, msg, is_checked_in = self.auth.db.toggle_diet_checkin(
                user_id, date_str, meal_key
            )
            checkin_ok = success
            if success:
                # 按计划热量累计当日摄入：打卡计入，取消扣减
                meal_calories = self._get_meal_planned_calories(date_str, meal_key)
                delta = meal_calories if is_checked_in else -meal_calories
                if delta:
                    self.auth.db.add_daily_calorie(
                        user_id, date_str, delta, source="diet"
                    )
                # 检查当日是否三餐全完成
                day_checks = self.auth.db.get_diet_checkins(user_id, date_str)
                main_meals = {"breakfast", "lunch", "dinner"}
                all_done = all(day_checks.get(m, False) for m in main_meals)
                if all_done:
                    self._show_diet_motivation(date_str, user_id)

        except Exception as e:
            pass
        finally:
            # 重新渲染
            if self.current_diet:
                self._render_diet(self.current_diet)

        # 渲染完成后，延迟检查本周是否全部完成
        if checkin_ok:
            self.frame.after(300, self._check_week_completion)

    def _get_meal_planned_calories(self, date_str: str, meal_key: str) -> float:
        """获取指定日期某餐的计划热量（kcal），用于打卡时累计当日摄入"""
        try:
            if not self.current_week_monday:
                return 0.0
            day_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            day_index = (day_date - self.current_week_monday).days
            weekly = (self.current_diet or {}).get("weekly_diets", [])
            if 0 <= day_index < len(weekly):
                meals = weekly[day_index].get("meals", {})
                meal_data = meals.get(meal_key, {})
                return float(meal_data.get("calories", 0) or 0)
            # 向后兼容：无 weekly_diets 时用 daily_meals
            daily = (self.current_diet or {}).get("daily_meals", {})
            meal_data = daily.get(meal_key, {})
            return float(meal_data.get("calories", 0) or 0)
        except Exception:
            return 0.0

    def _show_diet_motivation(self, date_str: str, user_id: int):
        """饮食满分激励弹窗"""
        quotes = [
            "今天吃得很棒！每一口都是对自己的投资 💪",
            "自律的饮食，是最好的养生！🌟",
            "管住嘴的你，离目标又近了一步！🔥",
            "饮食满分！今天也是认真生活的一天 ✨",
            "吃得健康的人，运气都不会太差 🍀",
        ]
        import random
        quote = random.choice(quotes)

        # 计算本周数据
        monday_str = self._get_week_monday_str()
        sunday_str = self._get_week_sunday_str()
        try:
            stats = self.auth.db.get_weekly_diet_stats(user_id, monday_str, sunday_str)
            completed = stats.get("completed_days", 0)
            pct = stats.get("completion_pct", 0)
        except Exception:
            completed = 0
            pct = 0

        messagebox.showinfo(
            "今日饮食满分！",
            f"{quote}\n\n本周已完成 {completed}/7 天 ({pct}%)"
        )

    def _check_week_completion(self):
        """检测本周是否 7 天全部完成，触发弹窗"""
        if self._week_complete_shown:
            return
        user_id = self.auth.get_current_user_id()
        if not user_id or not self.current_week_monday:
            return

        # 检查 7 天是否全部三餐完成
        all_complete = True
        for day_index in range(7):
            day_date = self.current_week_monday + timedelta(days=day_index)
            date_str = day_date.isoformat()
            try:
                day_checks = self.auth.db.get_diet_checkins(user_id, date_str)
                main_meals = {"breakfast", "lunch", "dinner"}
                if not all(day_checks.get(m, False) for m in main_meals):
                    all_complete = False
                    break
            except Exception:
                all_complete = False
                break

        if all_complete:
            self._week_complete_shown = True
            self.frame.after(200, self._on_week_complete)

    def _on_week_complete(self):
        """本周完成弹窗"""
        go_new = messagebox.askyesno(
            "本周饮食全部完成！",
            "🎉 恭喜！本周 7 天的饮食计划全部完成！\n\n"
            "是否开始新一周的饮食计划？"
        )
        if go_new:
            # 确认是否要修改身体信息
            update_body = messagebox.askyesno(
                "确认身体信息",
                "将基于当前身体信息生成新一周的随机食谱。\n\n"
                "如需修改身高/体重/目标，请前往「身体信息」页面。\n\n"
                "点击「是」直接生成新一周计划\n"
                "点击「否」先去修改身体信息"
            )
            if update_body:
                self._start_new_week()
            else:
                # 设置待处理标志，去身体信息页面
                self._pending_new_week = True
                if self._main_view:
                    self._main_view._switch_page("body")
        else:
            self._week_complete_shown = False  # 允许下次再弹

    def _start_new_week(self):
        """推进到新一周，重新生成饮食计划"""
        # 推进到下周
        self.current_week_monday = self.current_week_monday + timedelta(days=7)
        self.selected_day_index = 0
        self._pending_new_week = False
        self._week_complete_shown = False
        self._diet_confirmed = False  # 新周进入审核模式

        # 重新生成饮食计划
        self._do_generate_diet()

    def _render_meal_card(self, meal_key, meal_label, meal_data,
                           is_muscle_gain=False, date_str="", user_id=None):
        """渲染一餐的卡片，含打卡按钮"""
        card = tk.Frame(self.diet_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 8))

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 标题 + 热量 + 打卡按钮
        header = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        header.pack(fill="x")

        tk.Label(header, text=meal_label, font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(side="left")

        calorie_text = f"{meal_data['calories']} kcal"
        if is_muscle_gain and meal_data.get("protein"):
            calorie_text += f"  |  蛋白 {meal_data['protein']}g"

        # 打卡状态查询
        is_checked = False
        is_snack = (meal_key == "snacks")
        if user_id and date_str:
            try:
                day_checks = self.auth.db.get_diet_checkins(user_id, date_str)
                is_checked = day_checks.get(meal_key, False)
            except Exception:
                pass

        # 打卡按钮 —— 加餐用跳过样式
        if is_snack:
            if is_checked:
                btn_text = "✓ 已吃"
                btn_bg = "#2ECC71"
                btn_fg = Colors.BG_MAIN
            else:
                btn_text = "跳过"
                btn_bg = Colors.BG_TERTIARY
                btn_fg = Colors.TEXT_SECONDARY
        else:
            if is_checked:
                btn_text = "✓ 已吃"
                btn_bg = "#2ECC71"
                btn_fg = Colors.BG_MAIN
            else:
                btn_text = "立即打卡"
                btn_bg = Colors.GOLD_PRIMARY
                btn_fg = Colors.BG_MAIN

        checkin_btn = tk.Button(
            header,
            text=btn_text,
            font=Fonts.SMALL,
            fg=btn_fg,
            bg=btn_bg,
            activeforeground=btn_fg,
            activebackground=btn_bg,
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=2,
            bd=0,
            command=lambda mk=meal_key, ds=date_str, uid=user_id: (
                self._handle_diet_checkin(mk, ds, uid) if not is_snack or not is_checked
                else self._handle_diet_checkin(mk, ds, uid)
            ),
        )
        checkin_btn.pack(side="right", padx=(10, 0))

        tk.Label(header, text=calorie_text, font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="right")

        # 食材列表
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
        self._llm_diet = LLMAdapter(db=self.auth.db)  # 刷新 LLM 配置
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
