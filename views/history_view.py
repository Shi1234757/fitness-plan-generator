"""
健身计划生成器 — 历史记录页面
查看、浏览和删除历史训练计划
"""

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL


class HistoryView:
    """历史计划页面"""

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.plans = []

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
        # 上半部分：历史列表
        list_container = tk.Frame(self.frame, bg=Colors.BG_MAIN, height=200)
        list_container.pack(fill="x", padx=15, pady=(15, 0))
        list_container.pack_propagate(False)

        tk.Label(
            list_container,
            text="历史训练计划",
            font=Fonts.TITLE_CARD,
            fg=Colors.GOLD_PRIMARY,
            bg=Colors.BG_MAIN,
        ).pack(anchor="w", padx=10, pady=(5, 5))

        # 列表
        list_frame = tk.Frame(list_container, bg=Colors.BG_TERTIARY)
        list_frame.pack(fill="both", expand=True, padx=5)

        self.listbox = tk.Listbox(
            list_frame,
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
        self.listbox.pack(side="left", fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        # 鼠标滚轮滚动支持 — 递归绑定到所有子组件
        self._bind_mousewheel_recursive(list_container)

        # 滚动条
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=scrollbar.set)

        # 按钮区
        btn_frame = tk.Frame(self.frame, bg=Colors.BG_MAIN)
        btn_frame.pack(fill="x", padx=15, pady=8)

        self.delete_btn = tk.Button(
            btn_frame,
            text="删除选中计划",
            font=Fonts.SMALL,
            fg=Colors.ERROR,
            bg=Colors.BG_SECONDARY,
            activeforeground=Colors.BG_MAIN,
            activebackground=Colors.ERROR,
            relief="flat",
            cursor="hand2",
            padx=15,
            pady=4,
            bd=0,
            command=self._delete_plan,
        )
        self.delete_btn.pack(side="left")

        self.count_label = tk.Label(
            btn_frame,
            text=f"共 {len(self.plans)} 条记录",
            font=Fonts.SMALL,
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_MAIN,
        )
        self.count_label.pack(side="right", padx=10)

        # 中段：体重 & 饮食变化历史（新增）
        self._build_body_history_section()

        # 下半部分：计划预览
        self.preview_area = tk.Frame(self.frame, bg=Colors.BG_MAIN)
        self.preview_area.pack(fill="both", expand=True, padx=15, pady=10)

        # 为预览区域递归绑定滚轮事件
        self._bind_mousewheel_recursive(self.preview_area)

        self._show_empty_preview()

    def _build_body_history_section(self):
        """构建体重 & 饮食变化历史区块"""
        container = tk.Frame(self.frame, bg=Colors.BG_MAIN, height=190)
        container.pack(fill="x", padx=15, pady=(0, 0))
        container.pack_propagate(False)

        tk.Label(container, text="体重 & 饮食变化历史", font=Fonts.TITLE_CARD,
                 fg=Colors.GOLD_PRIMARY, bg=Colors.BG_MAIN,
                 anchor="w").pack(fill="x", padx=10, pady=(5, 5))

        columns = tk.Frame(container, bg=Colors.BG_MAIN)
        columns.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        # 左列：体重历史
        weight_col = tk.Frame(columns, bg=Colors.BG_TERTIARY)
        weight_col.pack(side="left", fill="both", expand=True, padx=(0, 4))
        tk.Label(weight_col, text="  体重记录", font=Fonts.BODY_BOLD,
                 fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
                 anchor="w").pack(fill="x", pady=(4, 2))
        self.weight_list = tk.Listbox(
            weight_col, font=Fonts.SMALL, bg=Colors.BG_TERTIARY,
            fg=Colors.TEXT_PRIMARY, relief="flat", bd=0,
            highlightthickness=0, activestyle="none", height=5,
        )
        self.weight_list.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=(0, 4))
        w_scroll = tk.Scrollbar(weight_col, orient="vertical", command=self.weight_list.yview)
        w_scroll.pack(side="right", fill="y", pady=(0, 4))
        self.weight_list.configure(yscrollcommand=w_scroll.set)

        # 右列：每日热量历史
        cal_col = tk.Frame(columns, bg=Colors.BG_TERTIARY)
        cal_col.pack(side="left", fill="both", expand=True, padx=(4, 0))
        tk.Label(cal_col, text="  每日热量摄入", font=Fonts.BODY_BOLD,
                 fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
                 anchor="w").pack(fill="x", pady=(4, 2))
        self.calorie_list = tk.Listbox(
            cal_col, font=Fonts.SMALL, bg=Colors.BG_TERTIARY,
            fg=Colors.TEXT_PRIMARY, relief="flat", bd=0,
            highlightthickness=0, activestyle="none", height=5,
        )
        self.calorie_list.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=(0, 4))
        c_scroll = tk.Scrollbar(cal_col, orient="vertical", command=self.calorie_list.yview)
        c_scroll.pack(side="right", fill="y", pady=(0, 4))
        self.calorie_list.configure(yscrollcommand=c_scroll.set)

        self._bind_mousewheel_recursive(container)

    def _load_body_history(self):
        """加载体重与每日热量历史记录"""
        user_id = self.auth.get_current_user_id()
        if not user_id:
            return

        # 体重历史（倒序，最新在前）
        weight_logs = self.auth.db.get_weight_history(user_id, limit=30)
        self.weight_list.delete(0, "end")
        for log in weight_logs:
            recorded = str(log.get("recorded_at", ""))[:10]
            self.weight_list.insert("end", f"  {recorded}  {log.get('weight', 0)} kg")

        # 每日热量历史（倒序）
        calorie_logs = self.auth.db.get_calorie_history(user_id, limit=30)
        self.calorie_list.delete(0, "end")
        for log in calorie_logs:
            self.calorie_list.insert(
                "end", f"  {log.get('date_str', '')}  {log.get('calories', 0):.0f} kcal"
            )

    # ============================================================
    # 数据加载
    # ============================================================

    def _load_plans(self):
        """加载历史计划"""
        user_id = self.auth.get_current_user_id()
        self.plans = self.auth.db.get_user_plans(user_id)

        self.listbox.delete(0, "end")
        for plan in self.plans:
            created = plan.get("created_at", "")
            label = f"  {created}"
            self.listbox.insert("end", label)

        self.count_label.config(text=f"共 {len(self.plans)} 条记录")

    def _on_select(self, event):
        """选中计划显示预览"""
        selection = self.listbox.curselection()
        if not selection:
            return

        idx = selection[0]
        if idx >= len(self.plans):
            return

        plan_data = self.plans[idx]
        self._show_preview(plan_data)

    # ============================================================
    # 预览
    # ============================================================

    def _show_preview(self, plan_record):
        """显示计划预览"""
        for widget in self.preview_area.winfo_children():
            widget.destroy()

        card = tk.Frame(self.preview_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="both", expand=True)

        inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        inner.pack(fill="x", padx=PADDING_LARGE, pady=PADDING_MEDIUM)

        # 生成时间
        tk.Label(inner, text=f"生成时间：{plan_record.get('created_at', '')}",
                 font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY,
                 bg=Colors.BG_SECONDARY).pack(anchor="w")

        # 解析计划内容
        try:
            plan = json.loads(plan_record.get("plan_data", "{}"))
            overview = plan.get("overview", {})
            schedule = plan.get("weekly_schedule", [])
        except:
            tk.Label(inner, text="计划数据无法解析", font=Fonts.BODY,
                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(pady=10)
            return

        # 概览统计
        if overview:
            stats = tk.Frame(inner, bg=Colors.BG_SECONDARY)
            stats.pack(fill="x", pady=(8, 10))

            bmi = overview.get("bmi", {})
            info_items = [
                f"BMI: {bmi.get('value', '-')} ({bmi.get('category', '-')})",
                f"BMR: {overview.get('bmr', '-')} kcal",
                f"TDEE: {overview.get('tdee', '-')} kcal",
                f"强度: {overview.get('intensity_level', '-')}",
                f"目标: {overview.get('target_daily_calories', '-')} kcal",
            ]
            for item in info_items:
                tk.Label(stats, text=item, font=Fonts.SMALL,
                         fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
                         padx=8).pack(side="left")

        # 每日摘要（紧凑模式）
        if schedule:
            title_frame = tk.Frame(inner, bg=Colors.BG_SECONDARY)
            title_frame.pack(fill="x")
            tk.Label(title_frame, text="训练安排", font=Fonts.BODY_BOLD,
                     fg=Colors.GOLD_PRIMARY, bg=Colors.BG_SECONDARY).pack(anchor="w")

            for day in schedule:
                day_frame = tk.Frame(inner, bg=Colors.BG_TERTIARY)
                day_frame.pack(fill="x", pady=1)

                tag_color = Colors.GOLD_PRIMARY
                tag = day.get("tag", "")
                if tag == "有氧":
                    tag_color = Colors.SUCCESS
                elif tag == "休息":
                    tag_color = Colors.TEXT_DISABLED

                tk.Label(day_frame, text=f"  {day.get('weekday', '')}",
                         font=Fonts.BODY, fg=Colors.TEXT_PRIMARY,
                         bg=Colors.BG_TERTIARY, width=6, anchor="w").pack(side="left", ipady=3)

                tk.Label(day_frame, text=day.get("title", ""),
                         font=Fonts.BODY, fg=Colors.TEXT_PRIMARY,
                         bg=Colors.BG_TERTIARY, anchor="w").pack(side="left", fill="x", ipady=3)

                tk.Label(day_frame, text=f" {tag} ",
                         font=Fonts.SMALL, fg=Colors.BG_MAIN,
                         bg=tag_color).pack(side="right", ipady=1)

        # 为动态渲染的预览内容递归绑定滚轮事件
        self._bind_mousewheel_recursive(self.preview_area)

    def _show_empty_preview(self):
        """空预览提示"""
        for widget in self.preview_area.winfo_children():
            widget.destroy()
        card = tk.Frame(self.preview_area, bg=Colors.BG_SECONDARY)
        card.pack(fill="both", expand=True)
        tk.Label(card, text="选择一条记录查看计划详情", font=Fonts.BODY,
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_SECONDARY).pack(expand=True)

    # ============================================================
    # 删除
    # ============================================================

    def _delete_plan(self):
        """删除选中的计划"""
        selection = self.listbox.curselection()
        if not selection:
            return
        idx = selection[0]
        if idx >= len(self.plans):
            return

        plan = self.plans[idx]
        created = plan.get("created_at", "未知")

        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要删除 {created} 的训练计划吗？\n此操作不可恢复。",
        )
        if confirm:
            user_id = self.auth.get_current_user_id()
            self.auth.db.delete_plan(plan["id"], user_id)
            self._load_plans()
            self._show_empty_preview()

    # ============================================================
    # 页面控制
    # ============================================================

    def show(self):
        self.frame.pack(fill="both", expand=True)
        self._load_plans()
        self._load_body_history()

    def hide(self):
        self.frame.pack_forget()
