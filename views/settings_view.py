"""
健身计划生成器 — 设置页面
LLM API 配置、功能开关
"""

import tkinter as tk
from tkinter import messagebox
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors, Fonts, PADDING_LARGE, PADDING_MEDIUM, PADDING_SMALL
from engine.llm_adapter import LLMAdapter


class SettingsView:
    """设置页面 — LLM 配置"""

    def __init__(self, parent: tk.Frame, auth_manager):
        self.parent = parent
        self.auth = auth_manager
        self.db = auth_manager.db
        self.llm = LLMAdapter(db=self.db)

        self.frame = tk.Frame(parent, bg=Colors.BG_MAIN)
        self._build_ui()

    def _build_ui(self):
        """构建设置页面 UI"""
        inner = tk.Frame(self.frame, bg=Colors.BG_MAIN)
        inner.pack(fill="both", expand=True, padx=30, pady=20)

        # 页面标题
        tk.Label(
            inner, text="LLM 智能调整设置",
            font=Fonts.TITLE_CARD, fg=Colors.GOLD_PRIMARY, bg=Colors.BG_MAIN,
        ).pack(anchor="w", pady=(0, 5))

        tk.Label(
            inner,
            text="配置 AI 接口后，可在训练/饮食计划中使用自然语言描述修改需求。\n"
                 "支持 DeepSeek、通义千问、Kimi、Ollama 等兼容 OpenAI 接口的服务。",
            font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg=Colors.BG_MAIN,
            justify="left",
        ).pack(anchor="w", pady=(0, 20))

        # 全局开关
        switch_frame = tk.Frame(inner, bg=Colors.BG_MAIN)
        switch_frame.pack(fill="x", pady=(0, 16))

        self.enabled_var = tk.BooleanVar(
            value=self.db.get_setting("llm_enabled") == "true"
        )
        self.enabled_cb = tk.Checkbutton(
            switch_frame,
            text="启用 LLM 智能调整",
            variable=self.enabled_var,
            font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_MAIN,
            selectcolor=Colors.BG_TERTIARY,
            activeforeground=Colors.GOLD_PRIMARY,
            activebackground=Colors.BG_MAIN,
            command=self._on_enabled_toggle,
        )
        self.enabled_cb.pack(side="left")

        # API 配置卡片
        card = tk.Frame(inner, bg=Colors.BG_SECONDARY)
        card.pack(fill="x", pady=(0, 20))

        card_inner = tk.Frame(card, bg=Colors.BG_SECONDARY)
        card_inner.pack(fill="x", padx=20, pady=16)

        # API 地址
        tk.Label(
            card_inner, text="API 地址",
            font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w")

        self.url_entry = tk.Entry(
            card_inner, font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
            relief="flat", bd=0, insertbackground=Colors.GOLD_PRIMARY,
        )
        self.url_entry.pack(fill="x", ipady=6, pady=(4, 14))
        self.url_entry.insert(0, self.db.get_setting("llm_base_url") or "")

        # API Key
        tk.Label(
            card_inner, text="API Key",
            font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w")

        self.key_entry = tk.Entry(
            card_inner, font=Fonts.BODY, show="•",
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
            relief="flat", bd=0, insertbackground=Colors.GOLD_PRIMARY,
        )
        self.key_entry.pack(fill="x", ipady=6, pady=(4, 14))
        self.key_entry.insert(0, self.db.get_setting("llm_api_key") or "")

        # 模型名
        tk.Label(
            card_inner, text="模型名称",
            font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_SECONDARY,
        ).pack(anchor="w")

        self.model_entry = tk.Entry(
            card_inner, font=Fonts.BODY,
            fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
            relief="flat", bd=0, insertbackground=Colors.GOLD_PRIMARY,
        )
        self.model_entry.pack(fill="x", ipady=6, pady=(4, 0))
        default_model = self.db.get_setting("llm_model") or LLMAdapter.DEFAULT_MODEL
        self.model_entry.insert(0, default_model)

        # 按钮行
        btn_row = tk.Frame(inner, bg=Colors.BG_MAIN)
        btn_row.pack(fill="x")

        self.save_btn = tk.Button(
            btn_row, text="保存设置",
            font=Fonts.BUTTON,
            fg=Colors.BG_MAIN, bg=Colors.GOLD_PRIMARY,
            activeforeground=Colors.BG_MAIN, activebackground=Colors.GOLD_ACTIVE,
            relief="flat", bd=0, cursor="hand2",
            padx=20, pady=8,
            command=self._save_settings,
        )
        self.save_btn.pack(side="left")

        self.test_btn = tk.Button(
            btn_row, text="测试连接",
            font=Fonts.BUTTON,
            fg=Colors.GOLD_PRIMARY, bg=Colors.BG_TERTIARY,
            activeforeground=Colors.GOLD_HOVER, activebackground=Colors.BG_TERTIARY,
            relief="flat", bd=0, cursor="hand2",
            padx=20, pady=8,
            command=self._test_connection,
        )
        self.test_btn.pack(side="left", padx=(12, 0))

        self.status_label = tk.Label(
            btn_row, text="",
            font=Fonts.SMALL, fg=Colors.TEXT_SECONDARY, bg=Colors.BG_MAIN,
        )
        self.status_label.pack(side="left", padx=(16, 0))

        # 常用服务快速填入
        tk.Label(
            inner, text="快速配置",
            font=Fonts.BODY_BOLD, fg=Colors.TEXT_PRIMARY, bg=Colors.BG_MAIN,
        ).pack(anchor="w", pady=(20, 8))

        presets_frame = tk.Frame(inner, bg=Colors.BG_MAIN)
        presets_frame.pack(fill="x")

        presets = [
            ("DeepSeek", "https://api.deepseek.com", "deepseek-chat"),
            ("通义千问", "https://dashscope.aliyuncs.com/compatible-mode", "qwen-plus"),
            ("Kimi (月之暗面)", "https://api.moonshot.cn", "moonshot-v1-8k"),
        ]
        for name, url, model in presets:
            btn = tk.Button(
                presets_frame, text=name,
                font=Fonts.SMALL,
                fg=Colors.TEXT_PRIMARY, bg=Colors.BG_TERTIARY,
                activeforeground=Colors.GOLD_PRIMARY, activebackground=Colors.BG_TERTIARY,
                relief="flat", bd=0, cursor="hand2",
                padx=14, pady=5,
                command=lambda u=url, m=model: self._apply_preset(u, m),
            )
            btn.pack(side="left", padx=(0, 8))

    # ============================================================
    # 事件处理
    # ============================================================

    def _on_enabled_toggle(self):
        """开关切换时即时保存"""
        self.db.set_setting("llm_enabled", "true" if self.enabled_var.get() else "false")

    def _apply_preset(self, url: str, model: str):
        """快速填入预设服务配置"""
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, url)
        self.model_entry.delete(0, "end")
        self.model_entry.insert(0, model)
        self.status_label.config(text=f"已填入 {url}", fg=Colors.TEXT_SECONDARY)

    def _save_settings(self):
        """保存 LLM 配置到数据库"""
        url = self.url_entry.get().strip()
        key = self.key_entry.get().strip()
        model = self.model_entry.get().strip()

        self.db.set_setting("llm_base_url", url)
        self.db.set_setting("llm_api_key", key)
        self.db.set_setting("llm_model", model)

        # 若用户填写了 API Key 但全局开关未设置，默认自动启用
        if key and self.db.get_setting("llm_enabled") is None:
            self.db.set_setting("llm_enabled", "true")
            self.enabled_var.set(True)

        # 重建 LLM 实例以刷新配置
        self.llm = LLMAdapter(db=self.db)

        self.status_label.config(text="设置已保存" + ("（已自动启用 LLM）" if key and self.enabled_var.get() else ""), fg=Colors.SUCCESS)

    def _test_connection(self):
        """测试 LLM 连接"""
        # 先保存当前输入
        self._save_settings()

        self.test_btn.config(state="disabled", text="连接中...")
        self.status_label.config(text="正在测试连接...", fg=Colors.WARNING)
        self.frame.update_idletasks()

        # 在新线程中执行，避免阻塞 UI
        def _run_test():
            ok, msg = self.llm.check_connection()
            self.frame.after(0, lambda: self._on_test_result(ok, msg))

        threading.Thread(target=_run_test, daemon=True).start()

    def _on_test_result(self, ok: bool, msg: str):
        """测试结果回调（主线程）"""
        self.test_btn.config(state="normal", text="测试连接")
        if ok:
            self.status_label.config(text=f"✅ {msg}", fg=Colors.SUCCESS)
        else:
            self.status_label.config(text=f"❌ {msg}", fg=Colors.ERROR)

    # ============================================================
    # 页面生命周期
    # ============================================================

    def show(self):
        """页面显示时刷新配置状态"""
        self.frame.pack(fill="both", expand=True)
        self.enabled_var.set(self.db.get_setting("llm_enabled") == "true")
        self.llm = LLMAdapter(db=self.db)

    def hide(self):
        """页面隐藏"""
        self.frame.pack_forget()
