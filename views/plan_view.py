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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.plan_generator import PlanGenerator
from engine.exporter import Exporter
from views.scrolled_frame import ScrolledFrame


class PlanView:
    """训练计划页面"""

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.generator = PlanGenerator()
        self.exporter = Exporter()
        self.current_plan = None
        self._diet_view = None  # 饮食页面引用，用于联动生成
        self._exercise_video_map = {}  # 动作名 -> 视频链接

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def set_diet_view(self, diet_view):
        """设置饮食页面引用，实现联动生成"""
        self._diet_view = diet_view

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
        self.auth.db.save_plan(user_id, plan_json)

        self.generate_btn.config(state="normal")
        self.status_label.config(text="计划已生成并保存", fg=Colors.SUCCESS)
        self._render_plan(plan)
        return True

    def _render_plan(self, plan):
        """渲染计划内容"""
        # 清空旧内容
        for widget in self.plan_area.winfo_children():
            widget.destroy()

        overview = plan["overview"]

        # 身体指标概览卡片
        stats_card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        stats_card.pack(fill="x", pady=(0, 15))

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

        # 每日计划
        self._build_exercise_video_map(plan)
        schedule = plan["weekly_schedule"]
        for day in schedule:
            self._render_day_card(day)

        # 每日提醒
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

    def _render_day_card(self, day):
        """渲染单日卡片"""
        card = tk.Frame(self.plan_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 8))

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 顶部：星期 + 标题 + 类型标签
        header = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        header.pack(fill="x")

        tk.Label(header, text=f"[{day['weekday']}]  {day['title']}",
                 font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY,
                 bg=Colors.BG_SECONDARY).pack(side="left")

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
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(side="left")

        # 热身
        warmup_text = day.get("warmup", "")
        if warmup_text:
            tk.Label(inner, text=f"热身：{warmup_text}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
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

            tk.Label(ex_frame, text=f"{ex['sets']} 组 × {ex['reps']}",
                     font=Fonts.BODY, fg=Colors.GOLD_PRIMARY,
                     bg=Colors.BG_TERTIARY).pack(side="left", padx=(0, 15))

            tk.Label(ex_frame, text=f"组休 {ex['rest_seconds']}s",
                     font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                     bg=Colors.BG_TERTIARY).pack(side="left")

            tk.Label(ex_frame, text=f"[{ex.get('group', '')}]",
                     font=Fonts.SMALL, fg=Colors.GOLD_ACTIVE,
                     bg=Colors.BG_TERTIARY).pack(side="right", padx=10)

        # 备注
        note_text = day.get("note", "")
        if note_text:
            tk.Label(inner, text=f"备注：{note_text}", font=Fonts.SMALL,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY,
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
        # 尝试加载最新计划
        user_id = self.auth.get_current_user_id()
        latest = self.auth.db.get_latest_plan(user_id)
        if latest:
            self.current_plan = self.generator.from_json(latest["plan_data"])
            self.export_btn.config(state="normal")
            self.status_label.config(text=f"最近计划: {latest['created_at']}", fg=Colors.TEXT_SECONDARY)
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
