"""
健身计划生成器 — 训练计划页面
展示和生成个性化减脂塑形训练计划
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import json
import webbrowser
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.plan_generator import PlanGenerator
from engine.exporter import Exporter
from engine.llm_adapter import LLMAdapter
from views.scrolled_frame import ScrolledFrame


class PlanView:
    """训练计划页面"""

    # 星期索引 -> 中文星期名
    WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.generator = PlanGenerator()
        self.exporter = Exporter()
        self.current_plan = None
        self.current_plan_id = None
        self._diet_view = None  # 饮食页面引用，用于联动生成
        self._exercise_video_map = {}  # 动作名 -> 视频链接
        self._checked_dates = set()  # 当前周已打卡的日期集合
        self._cycle_complete_shown = False  # 防止重复弹窗
        self._pending_new_cycle = False   # 身体信息更新后触发新周期
        self._main_view = None            # MainView 引用，用于页面导航
        self._plan_confirmed = False      # 计划是否已确认（审核模式）
        self._review_bar_frame = None     # 审核栏引用，用于刷新时移除
        self._use_llm = False             # 是否使用 LLM 智能调整
        self._llm = LLMAdapter()          # LLM 适配器实例

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def set_diet_view(self, diet_view):
        """设置饮食页面引用，实现联动生成"""
        self._diet_view = diet_view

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
            text="根据你的身体信息生成个性化减脂塑形计划",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
        ).pack(anchor="w")

        btn_frame = tk.Frame(top_section, bg=Colors.BG_MAIN)
        btn_frame.pack(fill="x", pady=(8, 0))

        self.generate_btn = tk.Button(
            btn_frame,
            text="生 成 训 练 计 划",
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
            command=self._generate_plan,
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
            command=self._export_plan,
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

        # 计划展示区（动态内容）
        self.plan_area = tk.Frame(self.content, bg=Colors.BG_MAIN)
        self.plan_area.pack(fill="x")

    # ============================================================
    # 计划生成
    # ============================================================

    def _generate_plan(self):
        """生成训练计划（按钮点击回调，同时联动生成饮食计划）"""
        success = self._do_generate_plan()

        # 联动：自动生成饮食计划
        if success and self._diet_view:
            self.status_label.config(text="计划已生成，正在联动生成饮食推荐...", fg=Colors.GOLD_PRIMARY)
            self.frame.update_idletasks()
            try:
                # 重置饮食的周一为本周一，与训练计划同步
                self._diet_view.current_week_monday = None
                self._diet_view._week_complete_shown = False
                self._diet_view._diet_confirmed = False
                diet_ok = self._diet_view._do_generate_diet()
                if diet_ok:
                    self.status_label.config(text="计划 & 饮食均已生成并保存", fg=Colors.SUCCESS)
                else:
                    self.status_label.config(text="计划已生成，饮食推荐未生成", fg=Colors.WARNING)
            except Exception as e:
                self.status_label.config(text=f"计划已生成，饮食生成出错：{e}", fg=Colors.WARNING)
        elif success:
            self.status_label.config(text="计划已生成并保存", fg=Colors.SUCCESS)

    def _do_generate_plan(self):
        """纯生成逻辑（供按钮点击和饮食页面联动调用）"""
        user_id = self.auth.get_current_user_id()
        info = self.auth.db.get_body_info(user_id)

        if not info:
            self._show_placeholder("请先在「身体信息」页面录入你的数据", Colors.WARNING)
            return False

        if not all([info.get("height"), info.get("weight"), info.get("age")]):
            self._show_placeholder("身体信息不完整，请补充身高、体重、年龄", Colors.WARNING)
            return False

        self.generate_btn.config(state="disabled")
        self.status_label.config(text="正在生成计划...", fg=Colors.GOLD_PRIMARY)
        self.frame.update_idletasks()

        try:
            # 调用引擎生成
            body_data = {
                "height": info["height"],
                "weight": info["weight"],
                "age": info["age"],
                "gender": info.get("gender", "男"),
                "goal": info.get("goal", "减脂"),
                "deficit_level": info.get("deficit_level", "标准"),
                "intensity_level": info.get("intensity_level", info.get("deficit_level", "标准")),
                "occupation": info["occupation"] or "",
                "activity_level": info["activity_level"] or "轻度活动",
            }

            # 从数据库动作库加载动作池，确保计划中的动作均可查询
            db_exercises = self.auth.db.get_exercises_for_plan()
            self.generator.set_exercise_library(db_exercises)

            plan = self.generator.generate_weekly_plan(body_data)
            self.current_plan = plan
            self.export_btn.config(state="normal")

            # 保存到数据库
            plan_json = self.generator.to_json(plan)
            ok, _, plan_id = self.auth.db.save_plan(user_id, plan_json)
            self.current_plan_id = plan_id

            self.status_label.config(text="计划已生成 — 请审核确认后开始打卡", fg=Colors.GOLD_PRIMARY)
            self._plan_confirmed = False  # 进入审核模式
            self._load_checkin_status()
            self._render_plan(plan)
            return True
        except Exception as e:
            self.generate_btn.config(state="normal")
            self.status_label.config(text=f"生成失败：{e}", fg=Colors.ERROR)
            messagebox.showerror("生成失败", f"无法生成训练计划：\n\n{e}")
            return False

    # ============================================================
    # 打卡系统
    # ============================================================

    # 连续打卡称号表
    _STREAK_TITLES = [
        (0, "今日尚未打卡"),
        (1, "第一天，好的开始！"),
        (2, "渐入佳境"),
        (4, "自律达人"),
        (7, "一周全勤！"),
        (14, "钢铁意志"),
        (21, "传奇之路"),
        (28, "永不放弃的战士"),
    ]

    # 打卡激励文案池
    _MOTIVATION_MSGS = [
        "太棒了！今天又坚持了！",
        "每一次打卡，都是对自己的承诺！",
        "你比昨天更强大！",
        "自律给我自由！",
        "今天的汗水是明天的勋章！",
        "继续加油，改变正在发生！",
        "不积跬步无以至千里！",
        "你正在创造更好的自己！",
        "放弃不难，但坚持一定很酷！",
        "今天的努力，明天看得见！",
    ]

    @staticmethod
    def _get_calendar_dates() -> list:
        """返回从本周一开始的 28 天日期列表（4 周）"""
        today = datetime.now().date()
        monday = today - timedelta(days=today.weekday())
        return [(monday + timedelta(days=i)).isoformat() for i in range(28)]

    @staticmethod
    def _get_streak_title(streak: int) -> str:
        """根据连续天数返回称号"""
        title = "今日尚未打卡"
        for threshold, t in PlanView._STREAK_TITLES:
            if streak >= threshold:
                title = t
        return title

    @staticmethod
    def _is_today(date_str: str) -> bool:
        return date_str == datetime.now().date().isoformat()

    def _load_checkin_status(self):
        """加载 4 周内已打卡的日期集合"""
        user_id = self.auth.get_current_user_id()
        if not user_id:
            self._checked_dates = set()
            return
        dates = self._get_calendar_dates()
        self._checked_dates = self.auth.db.get_checkin_dates_range(
            user_id, dates[0], dates[-1], self.current_plan_id
        )

    def _toggle_checkin(self, day_index: int, date_str: str):
        """切换某天的打卡状态（取消打卡需二次确认）"""
        if not self.current_plan_id:
            messagebox.showwarning("提示", "请先生成训练计划")
            return

        # 审核模式：未确认计划前不允许打卡
        if not self._plan_confirmed:
            messagebox.showinfo("计划审核中", "请先确认使用此计划后，再开始打卡。\n\n你可以在上方提出修改建议，或直接点击「确认使用此计划」。")
            return

        # 取消打卡前二次确认，防止误触
        is_cancelling = date_str in self._checked_dates
        if is_cancelling:
            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
                date_display = f"{date_obj.month}月{date_obj.day}日"
            except ValueError:
                date_display = date_str
            confirm = messagebox.askyesno(
                "取消打卡",
                f"确定要取消 {date_display} 的打卡记录吗？\n\n取消后连续打卡天数可能会中断。",
                icon="warning",
            )
            if not confirm:
                return

        user_id = self.auth.get_current_user_id()
        schedule = self.current_plan.get("weekly_schedule", [])
        duration = 0
        if day_index < len(schedule):
            dur_text = schedule[day_index].get("duration", "0分钟")
            try:
                duration = int("".join(c for c in dur_text if c.isdigit()))
            except ValueError:
                duration = 0

        ok, msg, checked_in = self.auth.db.toggle_workout_checkin(
            user_id, self.current_plan_id, date_str, duration
        )
        if ok:
            if checked_in:
                self._checked_dates.add(date_str)
            else:
                self._checked_dates.discard(date_str)
            self.status_label.config(text=msg, fg=Colors.SUCCESS)
            # 重新渲染以刷新日历和打卡状态
            self._render_plan(self.current_plan)
            # 打卡成功后弹出激励弹窗
            if checked_in:
                self.frame.after(150, self._show_motivation_popup)
        else:
            messagebox.showerror("错误", msg)

    def _show_motivation_popup(self):
        """每日打卡激励弹窗"""
        import random
        user_id = self.auth.get_current_user_id()
        streak = self.auth.db.get_checkin_streak(user_id)
        total = self.auth.db.get_all_time_checkin_count(user_id)
        title = self._get_streak_title(streak)

        msg = random.choice(self._MOTIVATION_MSGS)
        full_msg = (
            f"{msg}\n\n"
            f"连续打卡：{streak} 天 | 称号：{title}\n"
            f"累计打卡：{total} 次"
        )
        messagebox.showinfo("打卡成功！", full_msg)
        # 弹窗关闭后，检查 28 天周期是否完成
        self.frame.after(200, self._check_cycle_completion)

    def _check_cycle_completion(self):
        """检测 28 天训练周期是否全部完成"""
        if self._cycle_complete_shown:
            return
        user_id = self.auth.get_current_user_id()
        if not user_id or not self.current_plan:
            return

        dates = self._get_calendar_dates()
        checked = self.auth.db.get_checkin_dates_range(user_id, dates[0], dates[-1], self.current_plan_id)
        # 重新加载确保数据最新
        self._checked_dates = checked

        all_complete = len(checked) >= 28
        if all_complete:
            self._cycle_complete_shown = True
            self.frame.after(200, self._on_cycle_complete)

    def _on_cycle_complete(self):
        """28 天训练周期完成弹窗"""
        user_id = self.auth.get_current_user_id()
        streak = self.auth.db.get_checkin_streak(user_id) if user_id else 0
        total = self.auth.db.get_all_time_checkin_count(user_id) if user_id else 0

        go_new = messagebox.askyesno(
            "四周训练周期完成！",
            f"🎉 恭喜！四周 28 天训练计划全部完成！\n\n"
            f"连续打卡：{streak} 天 | 累计打卡：{total} 次\n\n"
            "是否开始新的训练周期？"
        )
        if go_new:
            update_body = messagebox.askyesno(
                "确认身体信息",
                "将基于当前身体信息生成新的训练计划与饮食推荐。\n\n"
                "点击「是」直接生成新周期计划\n"
                "点击「否」先去修改身体信息"
            )
            if update_body:
                self._start_new_cycle()
            else:
                self._pending_new_cycle = True
                if self._main_view:
                    self._main_view._switch_page("body")
        else:
            self._cycle_complete_shown = False

    def _start_new_cycle(self):
        """推进到新训练周期，重新生成训练计划 + 饮食计划"""
        self._pending_new_cycle = False
        self._cycle_complete_shown = False
        self._plan_confirmed = False  # 新周期进入审核模式
        self._checked_dates = set()

        # 重新生成训练计划
        self._do_generate_plan()

        # 如果饮食页面存在，也联动生成新饮食计划
        if self._diet_view:
            self._diet_view._pending_new_week = True
            # 重置饮食周一到本期训练周一
            from datetime import date, timedelta
            today = date.today()
            self._diet_view.current_week_monday = today - timedelta(days=today.weekday())
            self._diet_view.selected_day_index = 0
            self.frame.after(500, self._diet_view._start_new_week)

    # ============================================================
    # 审核模式 — 计划确认与反馈调整
    # ============================================================

    def _render_review_bar(self):
        """在计划顶部渲染审核/确认栏"""
        # 移除旧审核栏（重新渲染时）
        if self._review_bar_frame and self._review_bar_frame.winfo_exists():
            self._review_bar_frame.destroy()
        self._review_bar_frame = None

        if self._plan_confirmed:
            return  # 已确认，不显示审核栏

        bar = tk.Frame(self.plan_area, bg="#FFF8E1", highlightbackground=Colors.GOLD_PRIMARY,
                       highlightthickness=1)
        bar.pack(fill="x", pady=(0, 12))

        # 左侧提示
        inner = tk.Frame(bar, bg="#FFF8E1")
        inner.pack(fill="x", padx=16, pady=12)

        hint_row = tk.Frame(inner, bg="#FFF8E1")
        hint_row.pack(fill="x")

        tk.Label(hint_row, text="计划审核中",
                 font=("Microsoft YaHei", 14, "bold"),
                 fg=Colors.GOLD_PRIMARY, bg="#FFF8E1").pack(side="left")
        tk.Label(hint_row, text=" — 你可以提出修改建议，确认后再开始打卡",
                 font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg="#FFF8E1").pack(side="left")

        # AI 智能调整开关（始终显示，未配置时给出引导）
        self._llm = LLMAdapter(db=self.auth.db)
        ai_row = tk.Frame(inner, bg="#FFF8E1")
        ai_row.pack(fill="x", pady=(6, 0))

        if self._llm.enabled:
            self._use_llm_var = tk.BooleanVar(value=True)
            self._use_llm = True
            self._ai_cb = tk.Checkbutton(
                ai_row,
                text="💡 AI 智能调整（已启用 LLM，可理解自然语言需求）",
                variable=self._use_llm_var,
                font=Fonts.SMALL,
                fg="#5D4037",
                bg="#FFF8E1",
                selectcolor="#FFF8E1",
                activeforeground=Colors.GOLD_PRIMARY,
                activebackground="#FFF8E1",
                command=self._on_ai_toggle,
            )
            self._ai_cb.pack(side="left")
        else:
            tk.Label(
                ai_row,
                text="⚠️ 未配置 LLM，复杂自然语言需求（如“胸背一起练”）无法理解。",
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

        self.feedback_entry = tk.Entry(
            input_row,
            font=Fonts.SMALL,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_MAIN,
            relief="solid",
            bd=1,
        )
        self.feedback_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.feedback_entry.bind("<Return>", lambda e: self._regenerate_with_feedback())
        # 设置 placeholder
        self.feedback_entry.insert(0, "例：我想加入游泳 / 太累了降低强度 / 想多用哑铃训练...")
        self.feedback_entry.bind("<FocusIn>", self._clear_feedback_placeholder)
        self.feedback_entry.bind("<FocusOut>", self._restore_feedback_placeholder)

        tk.Button(
            input_row, text="根据建议重新生成",
            font=Fonts.SMALL,
            fg=Colors.BG_MAIN,
            bg="#FF9800",
            activebackground="#F57C00",
            relief="flat", bd=0,
            cursor="hand2",
            padx=14, pady=5,
            command=self._regenerate_with_feedback,
        ).pack(side="left", padx=(10, 0))

        # 快捷建议行（纯新增）：点击自动填入反馈输入框
        chip_row = tk.Frame(inner, bg="#FFF8E1")
        chip_row.pack(fill="x", pady=(0, 8))

        tk.Label(chip_row, text="💡 快捷建议：", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg="#FFF8E1").pack(side="left")
        suggestions = {
            "降低强度": "太累了，降低训练强度，减少组数",
            "加入游泳": "我想加入游泳，每周增加 1-2 次有氧",
            "少练腿": "减少腿部训练，少练腿",
            "增肌优先": "增肌优先，增加力量训练和组数",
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
                command=lambda v=value: self._fill_feedback(v),
            ).pack(side="left", padx=(4, 0))

        # 确认按钮
        btn_row = tk.Frame(inner, bg="#FFF8E1")
        btn_row.pack(fill="x")

        tk.Button(
            btn_row, text="确认使用此计划，开始打卡",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN,
            bg=Colors.SUCCESS,
            activebackground="#388E3C",
            relief="flat", bd=0,
            cursor="hand2",
            padx=20, pady=8,
            command=self._confirm_plan,
        ).pack(side="left")

        self._review_bar_frame = bar

    def _fill_feedback(self, text):
        """快捷建议：将建议文案填入反馈输入框（纯新增）"""
        self._clear_feedback_placeholder()
        self.feedback_entry.delete(0, "end")
        self.feedback_entry.insert(0, text)
        self.feedback_entry.config(fg=Colors.TEXT_PRIMARY)
        self.feedback_entry.focus_set()

    def _clear_feedback_placeholder(self, event=None):
        """点击输入框时清除 placeholder"""
        placeholder = "例：我想加入游泳 / 太累了降低强度 / 想多用哑铃训练..."
        if self.feedback_entry.get() == placeholder:
            self.feedback_entry.delete(0, "end")
            self.feedback_entry.config(fg=Colors.TEXT_PRIMARY)

    def _restore_feedback_placeholder(self, event=None):
        """失去焦点时空则恢复 placeholder"""
        placeholder = "例：我想加入游泳 / 太累了降低强度 / 想多用哑铃训练..."
        if not self.feedback_entry.get().strip():
            self.feedback_entry.insert(0, placeholder)
            self.feedback_entry.config(fg=Colors.TEXT_SECONDARY)

    def _on_ai_toggle(self):
        """AI 开关切换"""
        self._use_llm = self._use_llm_var.get()

    def _go_to_settings(self):
        """跳转到设置页"""
        if self._main_view:
            try:
                self._main_view._switch_page("settings")
            except Exception:
                pass

    def _regenerate_plan_via_llm(self, body_data: dict, feedback: str,
                                  exercises: list) -> tuple:
        """
        通过 LLM 重新生成训练计划。
        返回 (plan_dict, True) 成功，或 (None, False) 失败需降级。
        """
        import json

        # 提取当前计划的第一周（7天）作为参考
        current_week = []
        if self.current_plan and "weekly_schedule" in self.current_plan:
            current_week = self.current_plan["weekly_schedule"][:7]

        # 构建动作库摘要（只传名称和目标肌群，控制 token 消耗）
        exercise_summary = []
        for ex in exercises[:40]:  # 最多 40 个动作
            exercise_summary.append({
                "name": ex.get("name", ""),
                "category": ex.get("category", ""),
                "target": ex.get("target", ""),
            })

        system_prompt = (
            "你是一位专业的健身教练。用户提供了当前训练计划和修改建议，"
            "你需要返回调整后的7天训练计划JSON。\n\n"
            "规则：\n"
            "- 格式必须与给定结构严格一致\n"
            "- 每天包含: weekday, type, tag, exercises[], note\n"
            "- 每个动作包含: name(必须从动作库选择), sets, reps, rest_seconds, duration, note\n"
            "- type 只能从: 力量, 有氧, 休息, 力量+有氧, 休息+柔韧 中选择\n"
            "- 只能使用提供的动作库中的动作名称\n"
            "- 只返回 JSON，不要其他文字"
        )

        user_prompt = (
            f"用户身体数据：{json.dumps(body_data, ensure_ascii=False)}\n\n"
            f"当前训练计划（第一周7天）：\n{json.dumps(current_week, ensure_ascii=False, indent=2)}\n\n"
            f"可用动作库：\n{json.dumps(exercise_summary, ensure_ascii=False, indent=2)}\n\n"
            f"用户反馈：{feedback}\n\n"
            f"请返回调整后的7天训练计划JSON数组，每天一个元素。"
        )

        ok, content = self._llm.call(system_prompt, user_prompt, temperature=0.7)
        if not ok:
            return None, False

        parsed = LLMAdapter.extract_json(content)
        if not parsed:
            return None, False

        # LLM 可能返回纯数组或含 weekly_schedule 的对象
        if isinstance(parsed, list):
            new_week = parsed[:7]
        elif isinstance(parsed, dict) and "weekly_schedule" in parsed:
            new_week = parsed["weekly_schedule"][:7]
        else:
            return None, False

        # 校验基本结构
        if not isinstance(new_week, list) or len(new_week) == 0:
            return None, False

        # 用 LLM 返回的7天替换原计划第一周，再扩展为4周
        full_plan = self.current_plan.copy() if self.current_plan else {}
        full_schedule = list(new_week)
        # 使用现有引擎的 _expand_to_4_weeks 扩展
        try:
            expanded = self.generator._expand_to_4_weeks(
                new_week, body_data.get("goal", "减脂")
            )
            full_schedule = expanded
        except Exception:
            full_schedule = new_week  # 扩展失败则只用1周

        full_plan["weekly_schedule"] = full_schedule
        return full_plan, True

    def _regenerate_with_feedback(self):
        """根据用户反馈重新生成计划"""
        placeholder = "例：我想加入游泳 / 太累了降低强度 / 想多用哑铃训练..."
        feedback = self.feedback_entry.get().strip()
        if not feedback or feedback == placeholder:
            messagebox.showwarning("提示", "请先输入你的修改建议")
            return

        self.generate_btn.config(state="disabled")
        self.status_label.config(text="正在根据你的建议重新生成...", fg=Colors.GOLD_PRIMARY)
        self.frame.update_idletasks()

        user_id = self.auth.get_current_user_id()
        info = self.auth.db.get_body_info(user_id)
        if not info:
            self._show_placeholder("无法获取身体信息", Colors.WARNING)
            self.generate_btn.config(state="normal")
            return

        try:
            body_data = {
                "height": info["height"],
                "weight": info["weight"],
                "age": info["age"],
                "gender": info.get("gender", "男"),
                "goal": info.get("goal", "减脂"),
                "deficit_level": info.get("deficit_level", "标准"),
                "intensity_level": info.get("intensity_level", info.get("deficit_level", "标准")),
                "occupation": info["occupation"] or "",
                "activity_level": info["activity_level"] or "轻度活动",
            }
            db_exercises = self.auth.db.get_exercises_for_plan()
            self.generator.set_exercise_library(db_exercises)

            # 判断使用 LLM 还是关键词匹配
            plan = None
            llm_used = False
            if self._use_llm and self._llm.enabled:
                self.status_label.config(text="AI 思考中...", fg=Colors.GOLD_PRIMARY)
                self.frame.update_idletasks()
                plan, llm_used = self._regenerate_plan_via_llm(body_data, feedback, db_exercises)

            if plan is None:
                # LLM 不可用或失败，降级到关键词匹配
                if llm_used:
                    self.status_label.config(text="AI 调整失败，已切换为关键词匹配", fg=Colors.WARNING)
                    self.frame.update_idletasks()
                plan = self.generator.generate_weekly_plan(body_data, user_feedback=feedback)

            self.current_plan = plan
            self.export_btn.config(state="normal")

            # 清除旧计划的本周期打卡
            if self.current_plan_id:
                self.auth.db.clear_plan_checkins(user_id, self.current_plan_id)

            # 保存新计划
            plan_json = self.generator.to_json(plan)
            ok, _, plan_id = self.auth.db.save_plan(user_id, plan_json)
            self.current_plan_id = plan_id

            self._plan_confirmed = False  # 重新进入审核
            self._checked_dates = set()
            self._load_checkin_status()
            self._render_plan(plan)
            status_text = "已根据 AI 建议重新生成，请审核" if llm_used else "已根据建议重新生成，请再次审核"
            self.status_label.config(text=status_text, fg=Colors.GOLD_PRIMARY)
        except Exception as e:
            self.generate_btn.config(state="normal")
            self.status_label.config(text="重新生成失败", fg=Colors.ERROR)
            messagebox.showerror("错误", f"重新生成计划时出错：{e}")

    def _confirm_plan(self):
        """确认计划生效，开启打卡"""
        self._plan_confirmed = True

        # 清除审核栏
        if self._review_bar_frame and self._review_bar_frame.winfo_exists():
            self._review_bar_frame.destroy()
        self._review_bar_frame = None

        self.status_label.config(text="计划已确认，开始打卡吧！", fg=Colors.SUCCESS)

        # 刷新日历，移除审核栏，打卡功能恢复
        if self.current_plan:
            self._render_plan(self.current_plan)

    # ============================================================
    # 计划渲染
    # ============================================================

    def _render_plan(self, plan):
        """渲染计划内容：审核栏 → 连续打卡条 → 4周日历 → 身体指标 → 每日卡片 → 提醒"""
        # 清空旧内容
        for widget in self.plan_area.winfo_children():
            widget.destroy()

        # 审核栏（未确认时显示）
        self._render_review_bar()

        # 更新动作视频映射
        self._build_exercise_video_map(plan)

        overview = plan["overview"]

        # 1. 今日打卡高亮横幅
        self._render_today_banner()

        # 2. 连续打卡条
        self._render_streak_bar()

        # 3. 4 周日历网格
        self._render_calendar_grid(plan)

        # 3. 身体指标概览卡片
        stats_card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        stats_card.pack(fill="x", pady=(15, 15))

        stats = [
            ("训练目标", overview.get("goal_label", "减脂塑形")),
            ("BMI", f"{overview['bmi']['value']} ({overview['bmi']['category']})"),
            ("BMR", f"{overview['bmr']} kcal"),
            ("TDEE", f"{overview['tdee']} kcal"),
            ("目标摄入", f"{overview['target_daily_calories']} kcal/天"),
            ("训练方案强度", overview.get("training_intensity", overview.get("intensity_level", "-"))),
        ]

        # 根据目标显示强度档位和热量调整
        calorie_intensity = overview.get("calorie_intensity", "")
        if overview.get("deficit_level"):
            stats.insert(4, ("强度档位", calorie_intensity or overview["deficit_level"]))
            stats.insert(5, ("热量缺口", f"{overview.get('deficit', '-')} kcal/天"))
        elif overview.get("surplus"):
            stats.insert(4, ("强度档位", calorie_intensity))
            stats.insert(5, ("热量盈余", f"+{overview['surplus']} kcal/天"))
        elif overview.get("calorie_intensity"):
            stats.insert(4, ("强度档位", calorie_intensity))

        stats_inner = tk.Frame(stats_card, bg=Colors.BG_SECONDARY)
        stats_inner.pack(fill="x", padx=PADDING_LARGE, pady=12)

        tk.Label(stats_inner, text="身体指标分析", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        stat_row = tk.Frame(stats_inner, bg=Colors.BG_SECONDARY)
        stat_row.pack(fill="x", pady=(8, 0))

        for i, (label, value) in enumerate(stats):
            item = tk.Frame(stat_row, bg=Colors.BG_SECONDARY)
            item.pack(side="left", padx=(0, 25))
            tk.Label(item, text=label, font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                     bg=Colors.BG_SECONDARY).pack()
            tk.Label(item, text=value, font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY,
                     bg=Colors.BG_SECONDARY).pack()

        tk.Label(stats_inner, text=overview["note"], font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                 anchor="w", justify="left").pack(fill="x", pady=(8, 0))

        # 3.5 体重变化曲线图
        self._render_weight_chart()

        # 4. 每日计划详情卡片
        self._build_exercise_video_map(plan)
        schedule = plan["weekly_schedule"]
        cal_dates = self._get_calendar_dates()
        for i, day in enumerate(schedule):
            day = self._normalize_day(day)
            date_str = cal_dates[i] if i < len(cal_dates) else None
            is_checked = date_str in self._checked_dates if date_str else False
            is_today = self._is_today(date_str) if date_str else False
            self._render_day_card(day, i, date_str, is_checked, is_today)

        # 5. 每日提醒
        reminder_card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        reminder_card.pack(fill="x", pady=(10, 5))

        reminder_inner = tk.Frame(reminder_card, bg=Colors.BG_SECONDARY)
        reminder_inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        tk.Label(reminder_inner, text="每日提醒", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")

        for line in plan["daily_reminder"].split("\n"):
            if line.strip():
                tk.Label(reminder_inner, text=line.strip(), font=Fonts.SMALL,
                         fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                         anchor="w", justify="left").pack(fill="x")

        # 为新渲染的内容递归绑定滚轮事件
        self.scrolled.bind_all_mousewheel()

    def _render_weight_chart(self):
        """渲染体重变化曲线图（Canvas 手绘折线图，黑金主题）"""
        user_id = self.auth.get_current_user_id()
        if not user_id:
            return

        # 取最近 30 条体重记录（按日期倒序返回）
        logs = self.auth.db.get_weight_history(user_id, limit=30)
        if not logs:
            # 空数据提示卡片
            card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
            card.pack(fill="x", pady=(0, 15))
            inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
            inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

            tk.Label(inner, text="体 重 变 化 曲 线", font=Fonts.TITLE_CARD,
                     fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(fill="x")
            tk.Label(inner, text="暂无体重记录。保存「身体信息」后会自动记录当天体重，"
                                 "曲线将在这里展示你的体重变化趋势。",
                     font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
                     anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(10, 0))
            return

        # 转为按日期升序绘制
        logs = list(reversed(logs))

        card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 15))
        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 标题 + 最新体重
        title_row = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        title_row.pack(fill="x")
        tk.Label(title_row, text="体 重 变 化 曲 线", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY, anchor="w").pack(side="left")
        latest = logs[-1]
        tk.Label(title_row, text=f"最新 {latest['weight']} kg",
                 font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY,
                 bg=Colors.BG_SECONDARY).pack(side="right")

        # Canvas 手绘折线图
        canvas_w = 640
        canvas_h = 220
        canvas = tk.Canvas(inner, width=canvas_w, height=canvas_h,
                           bg=Colors.BG_SECONDARY, highlightthickness=0)
        canvas.pack(fill="x", pady=(10, 0))

        margin_l, margin_r, margin_t, margin_b = 52, 16, 24, 34
        plot_w = canvas_w - margin_l - margin_r
        plot_h = canvas_h - margin_t - margin_b

        weights = [float(l["weight"]) for l in logs]
        min_w, max_w = min(weights), max(weights)
        span = max_w - min_w
        if span < 0.5:
            span = 0.5
        lo = min_w - span * 0.15
        hi = max_w + span * 0.15

        # 横向网格线 + Y 轴刻度
        grid_rows = 4
        for i in range(grid_rows + 1):
            ratio = i / grid_rows
            y = margin_t + plot_h * ratio
            val = hi - (hi - lo) * ratio
            canvas.create_line(margin_l, y, canvas_w - margin_r, y,
                               fill=Colors.BG_TERTIARY, dash=(2, 3))
            canvas.create_text(margin_l - 8, y, text=f"{val:.1f}",
                               font=("Microsoft YaHei", 8),
                               fill=Colors.TEXT_SECONDARY, anchor="e")

        # 折线 + 数据点
        n = len(logs)
        points = []
        for i, log in enumerate(logs):
            x = margin_l + plot_w * (i / (n - 1) if n > 1 else 0.5)
            y = margin_t + plot_h * (1 - (float(log["weight"]) - lo) / (hi - lo))
            points.append((x, y, log))

        for i in range(1, n):
            canvas.create_line(points[i - 1][0], points[i - 1][1],
                               points[i][0], points[i][1],
                               fill=Colors.GOLD_PRIMARY, width=2, smooth=True)

        for i, (x, y, log) in enumerate(points):
            canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                               fill=Colors.GOLD_PRIMARY, outline=Colors.BG_MAIN)

        # X 轴日期标签（最多显示 6 个，均分采样）
        step = max(1, n // 6)
        for i in range(0, n, step):
            x, y, log = points[i]
            try:
                date_str = str(log["recorded_at"])[:10]
                date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
                label = f"{date_obj.month}/{date_obj.day}"
            except (ValueError, TypeError):
                label = f"{i + 1}"
            canvas.create_text(x, canvas_h - 14, text=label,
                               font=("Microsoft YaHei", 8),
                               fill=Colors.TEXT_SECONDARY)

        # 起始/结束标记
        if n > 1:
            canvas.create_text(margin_l, margin_t - 6,
                               text=f"{logs[0]['weight']}kg",
                               font=("Microsoft YaHei", 8),
                               fill=Colors.TEXT_SECONDARY, anchor="w")
            canvas.create_text(canvas_w - margin_r, margin_t - 6,
                               text=f"{logs[-1]['weight']}kg",
                               font=("Microsoft YaHei", 8, "bold"),
                               fill=Colors.GOLD_PRIMARY, anchor="e")

    def _render_streak_bar(self):
        """渲染连续打卡状态条"""
        user_id = self.auth.get_current_user_id()
        if not user_id:
            return

        streak = self.auth.db.get_checkin_streak(user_id)
        total = self.auth.db.get_all_time_checkin_count(user_id)
        title = self._get_streak_title(streak)

        # 计算 28 天完成率
        checked_count = len(self._checked_dates)
        total_days = 28
        rate = int(checked_count / total_days * 100)

        bar_frame = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        bar_frame.pack(fill="x", pady=(0, 10))

        inner = tk.Frame(bar_frame, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 连续打卡天数（大字）
        count_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        count_frame.pack(side="left")

        tk.Label(count_frame, text=str(streak),
                 font=("Microsoft YaHei", 32, "bold"),
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(side="left")
        tk.Label(count_frame, text=" 天连续打卡",
                 font=Fonts.BODY_BOLD,
                 fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY).pack(side="left", pady=(8, 0))

        # 称号
        title_bg = Colors.GOLD_PRIMARY if streak >= 7 else Colors.BG_TERTIARY
        title_fg = Colors.BG_MAIN if streak >= 7 else Colors.GOLD_PRIMARY
        tk.Label(inner, text=f" {title} ", font=Fonts.SMALL,
                 fg=title_fg, bg=title_bg, padx=10, pady=3).pack(side="left", padx=(20, 0))

        # 右侧统计
        right_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        right_frame.pack(side="right")

        tk.Label(right_frame, text=f"累计打卡 {total} 次",
                 font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                 bg=Colors.BG_SECONDARY).pack(side="left")

        tk.Label(right_frame, text=f" | 四周完成率 {rate}%",
                 font=Fonts.SMALL, fg=Colors.GOLD_PRIMARY,
                 bg=Colors.BG_SECONDARY).pack(side="left", padx=(6, 0))

    def _render_today_banner(self):
        """渲染今日打卡高亮横幅提示条
        未打卡 → 橙色警示横幅 + 立即打卡按钮
        已打卡 → 绿色祝贺横幅
        非日历日期（今天不在计划范围内）→ 不显示
        """
        user_id = self.auth.get_current_user_id()
        if not user_id:
            return

        today_str = datetime.now().date().isoformat()

        # 检查今天是否在日历范围内
        dates = self._get_calendar_dates()
        if today_str not in dates:
            return

        today_checked = today_str in self._checked_dates

        if today_checked:
            # ✅ 已完成状态
            banner = tk.Frame(self.plan_area, bg="#1B5E20")  # 深绿底
            banner.pack(fill="x", pady=(0, 10))

            inner = tk.Frame(banner, bg="#1B5E20")
            inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

            # 左侧图标 + 文字
            tk.Label(inner, text="✅", font=("Microsoft YaHei", 20),
                     fg="#FFFFFF", bg="#1B5E20").pack(side="left", padx=(0, 12))

            left_text = tk.Frame(inner, bg="#1B5E20")
            left_text.pack(side="left")
            tk.Label(left_text, text="今日训练已完成，太棒了！",
                     font=("Microsoft YaHei", 16, "bold"),
                     fg="#FFFFFF", bg="#1B5E20", anchor="w").pack(fill="x")
            tk.Label(left_text, text="继续保持，向着目标前进 💪",
                     font=Fonts.SMALL,
                     fg="#A5D6A7", bg="#1B5E20", anchor="w").pack(fill="x", pady=(2, 0))

            # 右侧统计
            right_frame = tk.Frame(inner, bg="#1B5E20")
            right_frame.pack(side="right")

            streak = self.auth.db.get_checkin_streak(user_id)
            total = self.auth.db.get_all_time_checkin_count(user_id)
            tk.Label(right_frame, text=f"连续 {streak} 天 | 累计 {total} 次",
                     font=Fonts.SMALL,
                     fg="#C8E6C9", bg="#1B5E20").pack()

        else:
            # ⚡ 未打卡状态 — 警示横幅
            banner = tk.Frame(self.plan_area, bg="#E65100")  # 深橙底
            banner.pack(fill="x", pady=(0, 10))

            inner = tk.Frame(banner, bg="#E65100")
            inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

            # 左侧图标 + 文字
            tk.Label(inner, text="⏰", font=("Microsoft YaHei", 20),
                     fg="#FFFFFF", bg="#E65100").pack(side="left", padx=(0, 12))

            left_text = tk.Frame(inner, bg="#E65100")
            left_text.pack(side="left")
            tk.Label(left_text, text="今天还没打卡哦，别忘记完成今日训练！",
                     font=("Microsoft YaHei", 16, "bold"),
                     fg="#FFFFFF", bg="#E65100", anchor="w").pack(fill="x")
            tk.Label(left_text, text="点击日历中「今天」的格子即可打卡 🔥",
                     font=Fonts.SMALL,
                     fg="#FFCC80", bg="#E65100", anchor="w").pack(fill="x", pady=(2, 0))

            # 右侧立即打卡按钮
            quick_btn = tk.Button(inner, text="⚡ 立即打卡",
                                  font=("Microsoft YaHei", 12, "bold"),
                                  fg="#FFFFFF", bg="#FF8C00",
                                  activebackground="#FF6D00", activeforeground="#FFFFFF",
                                  relief="flat", bd=0, padx=20, pady=8,
                                  cursor="hand2",
                                  command=lambda: self._quick_checkin_today(today_str, banner))
            quick_btn.pack(side="right")

    def _quick_checkin_today(self, today_str, banner_frame):
        """横幅「立即打卡」按钮的回调 — 完整刷新整个计划视图"""
        user_id = self.auth.get_current_user_id()
        if not user_id or not self.current_plan:
            return

        self.auth.db.toggle_workout_checkin(user_id, today_str)
        # 刷新 checked_dates 缓存
        self._checked_dates = self.auth.db.get_checkin_dates_range(
            user_id, self._start_date, self._end_date
        )
        # 完整重建整个计划视图（同步横幅 + streak + 日历）
        self._render_plan(self.current_plan)

    def _render_calendar_grid(self, plan):
        """渲染 7 列 × 4 行的 4 周日历网格"""
        schedule = plan.get("weekly_schedule", [])
        dates = self._get_calendar_dates()
        today_str = datetime.now().date().isoformat()

        # 训练类型 → 颜色映射
        tag_colors = {
            "力量": "#FF8C00",
            "有氧": "#4CAF50",
            "力量+有氧": Colors.GOLD_PRIMARY,
            "休息": "#555555",
            "休息+柔韧": "#7B68EE",
        }

        # 周标签
        week_labels = ["第 1 周 适应期", "第 2 周 进阶期",
                       "第 3 周 冲刺期", "第 4 周 恢复周"]

        # 日历容器
        cal_container = tk.Frame(self.plan_area, bg=Colors.BG_MAIN)
        cal_container.pack(fill="x", pady=(0, 5))

        tk.Label(cal_container, text="四 周 训 练 日 历",
                 font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY,
                 bg=Colors.BG_MAIN).pack(anchor="w", pady=(0, 8))

        # 星期表头
        header_row = tk.Frame(cal_container, bg=Colors.BG_MAIN)
        header_row.pack(fill="x")

        header_width = 130
        # 第一列：周标签
        tk.Frame(header_row, width=70, bg=Colors.BG_MAIN).pack(side="left")

        for d in ["一", "二", "三", "四", "五", "六", "日"]:
            hdr = tk.Frame(header_row, width=header_width, height=28, bg=Colors.BG_TERTIARY)
            hdr.pack(side="left", padx=1, pady=1)
            hdr.pack_propagate(False)
            tk.Label(hdr, text=f"周{d}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_TERTIARY).pack(expand=True)

        # 4 行周数据
        for week_num in range(4):
            week_row = tk.Frame(cal_container, bg=Colors.BG_MAIN)
            week_row.pack(fill="x")

            # 周标签（第一列）
            week_label = tk.Frame(week_row, width=70, height=60, bg=Colors.BG_SECONDARY)
            week_label.pack(side="left", padx=(0, 1), pady=1)
            week_label.pack_propagate(False)
            tk.Label(week_label, text=week_labels[week_num],
                     font=("Microsoft YaHei", 9),
                     fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY,
                     wraplength=65, justify="center").pack(expand=True)

            # 7 天格子
            for day_col in range(7):
                day_index = week_num * 7 + day_col
                date_str = dates[day_index] if day_index < len(dates) else ""

                is_checked = date_str in self._checked_dates
                is_today = date_str == today_str

                # 获取当天计划数据
                day_data = schedule[day_index] if day_index < len(schedule) else {}
                tag = day_data.get("tag", "—")
                short_tag = {"力量": "力量", "有氧": "有氧",
                             "力量+有氧": "力+氧", "休息+柔韧": "柔韧",
                             "休息": "休息"}.get(tag, "—")

                # 格子背景色
                if is_checked:
                    cell_bg = "#2D3A1F"  # 深绿色（已打卡）
                elif is_today:
                    cell_bg = "#3E2723"  # 深橙棕底（今天未打卡 → 警示感）
                else:
                    cell_bg = Colors.BG_SECONDARY

                # 格子边框色
                if is_today:
                    if is_checked:
                        border_color = Colors.GOLD_PRIMARY
                        border_width = 2
                    else:
                        border_color = "#FF6D00"  # 橙色粗边框（今天未打卡 → 突出提醒）
                        border_width = 3
                elif is_checked:
                    border_color = "#3D8B40"
                    border_width = 1
                else:
                    border_color = Colors.BG_TERTIARY
                    border_width = 1

                cell = tk.Frame(week_row, width=header_width, height=60,
                                bg=cell_bg, highlightbackground=border_color,
                                highlightthickness=border_width)
                cell.pack(side="left", padx=1, pady=1)
                cell.pack_propagate(False)

                # 日期数字
                try:
                    date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
                    date_display = f"{date_obj.month}/{date_obj.day}"
                except (ValueError, TypeError):
                    date_display = "—"

                date_label_color = Colors.GOLD_PRIMARY if (is_today and is_checked) else \
                                  "#FFFFFF" if is_today else Colors.TEXT_PRIMARY
                date_label = tk.Label(cell, text=date_display,
                                      font=("Microsoft YaHei", 11, "bold"),
                                      fg=date_label_color,
                                      bg=cell_bg, anchor="nw")
                date_label.place(x=4, y=2)

                # 右上角图标：已打卡 ✓ / 今天未打卡 ⏰
                if is_checked:
                    tk.Label(cell, text="✓", font=("Microsoft YaHei", 14, "bold"),
                             fg=Colors.SUCCESS, bg=cell_bg).place(relx=0.95, y=2, anchor="ne")
                elif is_today:
                    tk.Label(cell, text="⏰", font=("Microsoft YaHei", 14),
                             fg="#FF8A65", bg=cell_bg).place(relx=0.95, y=2, anchor="ne")

                # 训练类型标签
                tag_color = tag_colors.get(tag, "#555555")
                tag_lbl = tk.Label(cell, text=short_tag,
                                   font=("Microsoft YaHei", 8),
                                   fg="#FFFFFF", bg=tag_color,
                                   padx=4, pady=1)
                tag_lbl.place(x=4, rely=0.95, anchor="sw")

                # 点击区域内用透明按钮绑定打卡事件
                click_btn = tk.Button(
                    cell, text="",
                    font=("Microsoft YaHei", 1),
                    bg=cell_bg, activebackground=cell_bg,
                    relief="flat", bd=0, cursor="hand2",
                    command=lambda i=day_index, d=date_str: self._toggle_checkin(i, d),
                )
                click_btn.place(relwidth=1, relheight=1)

                # 今天标记
                if is_today:
                    today_label_fg = Colors.GOLD_PRIMARY if is_checked else "#FFFFFF"
                    today_label_bg = cell_bg if is_checked else "#FF6D00"
                    tk.Label(cell, text="今天", font=("Microsoft YaHei", 7, "bold"),
                             fg=today_label_fg, bg=today_label_bg,
                             padx=3, pady=1).place(relx=0.95, rely=0.95, anchor="se")

    def _build_exercise_video_map(self, plan):
        """根据计划数据建立动作名到视频链接的映射；缺失时尝试从动作库补齐。"""
        self._exercise_video_map = {}
        for day in plan.get("weekly_schedule", []):
            for ex in day.get("exercises", []):
                name = ex.get("name", "").strip()
                url = ex.get("video_url", "").strip()
                if name:
                    self._exercise_video_map[name] = url
        # 对没有视频链接的动作，回查数据库
        missing = [name for name, url in self._exercise_video_map.items() if not url]
        if missing:
            try:
                for ex in self.auth.db.get_exercises_for_plan():
                    name = ex.get("name", "").strip()
                    if name in missing and name not in self._exercise_video_map:
                        self._exercise_video_map[name] = ex.get("video_url", "").strip()
                    elif name in self._exercise_video_map and not self._exercise_video_map[name]:
                        self._exercise_video_map[name] = ex.get("video_url", "").strip()
            except Exception:
                pass

    def _open_exercise_video(self, name):
        """点击动作名称时打开对应的教学视频"""
        url = self._exercise_video_map.get(name, "").strip()
        if not url:
            messagebox.showinfo(
                "暂无视频",
                f"「{name}」暂无教学视频，请先到「动作库」页面为其添加国内平台视频链接。"
            )
            return
        try:
            webbrowser.open(url, new=2)
        except Exception as e:
            messagebox.showerror("打开失败", f"无法打开教学视频：{e}")

    def _normalize_day(self, day: dict) -> dict:
        """补全 day 字典的缺失字段，兼容历史数据或 LLM/关键词生成的精简结构"""
        if not isinstance(day, dict):
            day = {}
        normalized = dict(day)

        # 类型字段兼容
        if not normalized.get("type"):
            normalized["type"] = normalized.get("tag", "力量")
        if not normalized.get("tag"):
            normalized["tag"] = normalized.get("type", "力量")

        # 标题和时长
        if not normalized.get("title"):
            tag = normalized.get("tag", "训练")
            title_map = {
                "胸背训练日": "胸背力量训练",
                "肩腹训练日": "肩腹力量训练",
                "腿部训练日": "腿部力量训练",
                "游泳有氧": "游泳有氧训练",
                "力量": "力量训练",
                "有氧": "有氧训练",
                "休息": "休息日",
                "力量+有氧": "力量+有氧训练",
                "休息+柔韧": "恢复柔韧训练",
                "力量+柔韧": "力量+柔韧训练",
            }
            normalized["title"] = title_map.get(tag, f"{tag}训练")

        if not normalized.get("duration"):
            normalized["duration"] = "45-60分钟"

        if not normalized.get("weekday"):
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            normalized["weekday"] = weekdays[0]

        if "exercises" not in normalized:
            normalized["exercises"] = []

        return normalized

    def _render_day_card(self, day, day_index=0, date_str=None,
                          is_checked=False, is_today=False):
        """渲染单日卡片（含打卡功能）"""
        checked_bg = "#2D3A1F" if is_checked else Colors.BG_SECONDARY
        card = tk.Frame(self.plan_area, bg=checked_bg)
        card.pack(fill="x", pady=(0, 8))

        inner = tk.Frame(card, bg=checked_bg)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 顶部：打卡状态图标 + 星期 + 标题 + 类型标签
        header = tk.Frame(inner, bg=checked_bg)
        header.pack(fill="x")

        # 打卡状态图标
        if is_checked:
            check_label = tk.Label(
                header, text="✓", font=("Microsoft YaHei", 18, "bold"),
                fg=Colors.SUCCESS, bg=checked_bg,
            )
            check_label.pack(side="left", padx=(0, 6))

        weekday_text = f"[{day['weekday']}]"
        if is_today:
            weekday_text += "  今天"

        tk.Label(header, text=f"{weekday_text}  {day['title']}",
                 font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY,
                 bg=checked_bg).pack(side="left")

        tag_bg = {
            "力量": Colors.GOLD_ACTIVE,
            "有氧": Colors.SUCCESS,
            "力量+有氧": Colors.GOLD_PRIMARY,
            "休息": Colors.TEXT_DISABLED,
            "休息+柔韧": "#6B8E23",
        }.get(day["tag"], Colors.GOLD_PRIMARY)

        tk.Label(header, text=f" {day['tag']} ", font=Fonts.SMALL,
                 fg=Colors.BG_MAIN, bg=tag_bg, padx=6, pady=1).pack(side="left", padx=(10, 0))

        tk.Label(header, text=f"  约 {day['duration']}", font=Fonts.SMALL,
                 fg=Colors.TEXT_SECONDARY, bg=checked_bg).pack(side="left")

        # 打卡按钮
        if date_str:
            btn_frame = tk.Frame(header, bg=checked_bg)
            btn_frame.pack(side="right")

            if is_checked:
                bg_col, fg_col, text_btn = Colors.SUCCESS, Colors.BG_MAIN, "✓ 已打卡"
                hover_col = "#3D8B40"
            else:
                bg_col, fg_col, text_btn = Colors.GOLD_PRIMARY, Colors.BG_MAIN, "立 即 打 卡"
                hover_col = Colors.GOLD_HOVER

            checkin_btn = tk.Button(
                btn_frame,
                text=text_btn,
                font=Fonts.SMALL,
                fg=fg_col,
                bg=bg_col,
                activeforeground=fg_col,
                activebackground=hover_col,
                relief="flat",
                cursor="hand2",
                padx=12,
                pady=4,
                bd=0,
                command=lambda i=day_index, d=date_str: self._toggle_checkin(i, d),
            )
            checkin_btn.pack(side="right")

        # 热身
        warmup_text = day.get("warmup", "")
        if warmup_text:
            tk.Label(inner, text=f"热身：{warmup_text}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=checked_bg,
                     anchor="w", justify="left").pack(fill="x", pady=(4, 4))

        # 训练动作
        for ex in day.get("exercises", []):
            ex_frame = tk.Frame(inner, bg=Colors.BG_TERTIARY)
            ex_frame.pack(fill="x", pady=1)

            name = ex.get("name", "").strip()
            has_video = bool(self._exercise_video_map.get(name, "").strip())

            name_label = tk.Label(
                ex_frame,
                text=f"  {name}",
                font=Fonts.BODY_BOLD,
                fg=Colors.GOLD_PRIMARY if has_video else Colors.TEXT_PRIMARY,
                bg=Colors.BG_TERTIARY,
                width=18,
                anchor="w",
                cursor="hand2" if has_video else "arrow",
            )
            name_label.pack(side="left", ipady=4)
            if has_video:
                name_label.bind(
                    "<Button-1>",
                    lambda event, n=name: self._open_exercise_video(n)
                )

            tk.Label(ex_frame, text=f"{ex.get('sets', 1)} 组 × {ex.get('reps', '-')}",
                     font=Fonts.BODY, fg=Colors.GOLD_PRIMARY,
                     bg=Colors.BG_TERTIARY).pack(side="left", padx=(0, 15))

            rest = ex.get('rest_seconds', 0)
            tk.Label(ex_frame, text=f"组休 {rest}s" if rest > 0 else "",
                     font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                     bg=Colors.BG_TERTIARY).pack(side="left")

            tk.Label(ex_frame, text=f"[{ex.get('group', '')}]",
                     font=Fonts.SMALL, fg=Colors.GOLD_ACTIVE,
                     bg=Colors.BG_TERTIARY).pack(side="right", padx=10)

        # 备注
        note_text = day.get("note", "")
        if note_text:
            tk.Label(inner, text=f"备注：{note_text}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=checked_bg,
                     anchor="w", justify="left").pack(fill="x", pady=(4, 0))

    def _show_placeholder(self, msg, color=Colors.TEXT_SECONDARY):
        """显示占位提示"""
        for widget in self.plan_area.winfo_children():
            widget.destroy()
        tk.Label(
            self.plan_area,
            text=msg,
            font=Fonts.BODY,
            fg=color,
            bg=Colors.BG_MAIN,
        ).pack(pady=40)

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        self.frame.pack(fill="both", expand=True)
        self._llm = LLMAdapter(db=self.auth.db)  # 刷新 LLM 配置
        # 尝试加载最新计划
        user_id = self.auth.get_current_user_id()
        latest = self.auth.db.get_latest_plan(user_id)
        if latest:
            self.current_plan = self.generator.from_json(latest["plan_data"])
            self.current_plan_id = latest["id"]

            # 向后兼容：旧版 7 天计划自动扩展为 4 周
            schedule = self.current_plan.get("weekly_schedule", [])
            if len(schedule) == 7:
                detail_goal = self.current_plan.get("overview", {}).get("goal", "减脂")
                intensity = (self.current_plan.get("overview", {})
                             .get("training_intensity", "入门"))
                all_days = self.generator._expand_to_4_weeks(schedule, detail_goal, intensity)
                self.current_plan["weekly_schedule"] = all_days
                # 补充日历日期范围
                overview = self.current_plan.get("overview", {})
                if "calendar_start" not in overview:
                    today = datetime.now().date()
                    monday = today - timedelta(days=today.weekday())
                    end_sunday = monday + timedelta(days=27)
                    overview["calendar_start"] = monday.isoformat()
                    overview["calendar_end"] = end_sunday.isoformat()
                # 自动保存到数据库
                plan_json = self.generator.to_json(self.current_plan)
                self.auth.db.save_plan(user_id, plan_json)

            self.export_btn.config(state="normal")
            self.status_label.config(text=f"最近计划: {latest['created_at']}", fg=Colors.TEXT_SECONDARY)
            self._load_checkin_status()
            self._render_plan(self.current_plan)
        else:
            self._show_placeholder("尚未生成训练计划，点击上方按钮生成你的第一份计划！")

    # ============================================================
    # 导出
    # ============================================================

    def _export_plan(self):
        """导出训练计划为 PDF"""
        if not self.current_plan:
            messagebox.showwarning("提示", "请先生成训练计划")
            return

        user_id = self.auth.get_current_user_id()
        body_info = self.auth.db.get_body_info(user_id) or {}

        success, result = self.exporter.export_plan_pdf(
            self.current_plan, body_info, parent_window=self.frame.winfo_toplevel()
        )
        if success:
            self.status_label.config(text=f"已导出: {os.path.basename(result)}", fg=Colors.SUCCESS)
        else:
            if result != "已取消":
                messagebox.showerror("导出失败", result)

    def hide(self):
        self.frame.pack_forget()
