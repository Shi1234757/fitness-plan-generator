"""
可滚动容器组件
为各页面提供统一、可靠的 Canvas + Scrollbar 滚动支持，
自动随父容器大小变化调整内容宽度。
"""

import tkinter as tk
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Colors


class ScrolledFrame(tk.Frame):
    """
    带垂直滚动条的容器。
    使用方式：
        sf = ScrolledFrame(parent)
        sf.pack(fill="both", expand=True)
        # 把所有内容放到 sf.inner 中
    """

    def __init__(self, parent, **kwargs):
        # 颜色默认使用主背景
        kwargs.setdefault("bg", Colors.BG_MAIN)
        super().__init__(parent, **kwargs)

        # 内部网格布局：canvas 占满，scrollbar 在右侧
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self, bg=Colors.BG_MAIN, highlightthickness=0, bd=0
        )
        self.scrollbar = tk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.inner = tk.Frame(self.canvas, bg=Colors.BG_MAIN)
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw"
        )

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")

        # 绑定：内容/画布/本框架尺寸变化时同步
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.bind("<Configure>", self._on_frame_configure)

        # 鼠标滚轮
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.inner.bind("<MouseWheel>", self._on_mousewheel)

        self._pending_update = False

    # ============================================================
    # 尺寸同步
    # ============================================================

    def _on_frame_configure(self, event):
        """外层 Frame 尺寸变化时，让 canvas 占满整个可用区域"""
        if event.width <= 1 or event.height <= 1:
            return
        # 仅当滚动条可见时才预留其宽度
        if self.scrollbar.winfo_ismapped():
            sb_w = self.scrollbar.winfo_width()
        else:
            sb_w = 0
        new_w = max(event.width - sb_w, 1)
        self.canvas.configure(width=new_w, height=event.height)
        self.canvas.itemconfig(self.canvas_window, width=new_w)
        self._update_scrollregion()

    def _on_canvas_configure(self, event):
        """画布尺寸变化时同步内部窗口宽度"""
        self.canvas.itemconfig(self.canvas_window, width=event.width)
        self._update_scrollregion()

    def _on_inner_configure(self, event):
        """内部内容尺寸变化时更新滚动区域"""
        self._update_scrollregion()

    def _update_scrollregion(self):
        """延迟到空闲时更新滚动区域，避免频繁重绘"""
        if self._pending_update:
            return
        self._pending_update = True
        self.after_idle(self._do_update_scrollregion)

    def _do_update_scrollregion(self):
        self._pending_update = False
        # 先同步内部窗口高度，确保 bbox 能包含完整内容
        self.update_idletasks()
        req_h = self.inner.winfo_reqheight()
        if req_h > 1:
            self.canvas.itemconfig(self.canvas_window, height=req_h)
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=bbox)

    # ============================================================
    # 滚动
    # ============================================================

    def _on_mousewheel(self, event):
        """鼠标滚轮滚动"""
        delta = event.delta if abs(event.delta) <= 120 else int(event.delta / 120 * 120)
        self.canvas.yview_scroll(int(-1 * (delta / 30)), "units")

    def scroll_to_top(self):
        """滚动到顶部"""
        self.canvas.yview_moveto(0)

    def bind_all_mousewheel(self):
        """递归将鼠标滚轮绑定到 inner 及其所有子组件"""
        def _bind_recursive(widget):
            widget.bind("<MouseWheel>", self._on_mousewheel)
            for child in widget.winfo_children():
                _bind_recursive(child)
        _bind_recursive(self.inner)

    def refresh(self):
        """强制刷新滚动区域"""
        self._update_scrollregion()

    def ensure_min_height(self):
        """确保内部窗口至少与 canvas 同高，避免空白显示问题"""
        self.update_idletasks()
        canvas_h = self.canvas.winfo_height()
        if canvas_h > 1:
            self.canvas.itemconfig(self.canvas_window, height=canvas_h)
        self.refresh()
