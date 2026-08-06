"""
健身计划生成器 — 导出引擎
支持将训练计划和饮食方案导出为 PDF 文件
"""

import os
import sys
from datetime import datetime


# 查找系统中可用的中文字体
def _find_chinese_font():
    """在 Windows 上查找可用的中文字体文件"""
    fonts_dir = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    candidates = [
        "msyh.ttc",      # 微软雅黑
        "msyhbd.ttc",    # 微软雅黑粗体
        "simhei.ttf",    # 黑体
        "simsun.ttc",    # 宋体
        "msyh.ttf",      # 微软雅黑 (alternative)
    ]
    for name in candidates:
        path = os.path.join(fonts_dir, name)
        if os.path.isfile(path):
            return path
    return None


class Exporter:
    """计划/方案导出器"""

    def __init__(self):
        self._font_path = _find_chinese_font()
        self._fpdf = None

    @property
    def fpdf(self):
        """惰性初始化 fpdf，避免未安装时导入异常"""
        if self._fpdf is None:
            from fpdf import FPDF
            self._fpdf = FPDF
        return self._fpdf

    # ============================================================
    # 公共导出入口
    # ============================================================

    def export_plan_pdf(self, plan_data: dict, body_info: dict, parent_window=None):
        """导出训练计划为 PDF"""
        filename = self._ask_save_path("训练计划", parent_window)
        if not filename:
            return False, "已取消"

        try:
            pdf = self._create_pdf()
            self._write_plan_header(pdf, body_info)
            self._write_plan_overview(pdf, plan_data)
            self._write_plan_days(pdf, plan_data)
            pdf.output(filename)
            return True, filename
        except Exception as e:
            return False, f"导出失败: {e}"

    def export_diet_pdf(self, diet_data: dict, body_info: dict, parent_window=None):
        """导出饮食方案为 PDF"""
        filename = self._ask_save_path("饮食方案", parent_window)
        if not filename:
            return False, "已取消"

        try:
            pdf = self._create_pdf()
            self._write_diet_header(pdf, body_info)
            self._write_diet_overview(pdf, diet_data)
            self._write_diet_days(pdf, diet_data)
            pdf.output(filename)
            return True, filename
        except Exception as e:
            return False, f"导出失败: {e}"

    def export_full_report(self, plan_data: dict, diet_data: dict,
                           body_info: dict, parent_window=None):
        """导出完整报告（训练 + 饮食）"""
        filename = self._ask_save_path("完整健身报告", parent_window)
        if not filename:
            return False, "已取消"

        try:
            pdf = self._create_pdf()
            self._write_plan_header(pdf, body_info)
            self._write_plan_overview(pdf, plan_data)
            self._write_plan_days(pdf, plan_data)
            pdf.add_page()
            self._write_diet_header(pdf, body_info)
            self._write_diet_overview(pdf, diet_data)
            self._write_diet_days(pdf, diet_data)
            pdf.output(filename)
            return True, filename
        except Exception as e:
            return False, f"导出失败: {e}"

    def export_plan_pdf_bytes(self, plan_data: dict, body_info: dict) -> bytes:
        """服务端导出训练计划 PDF，返回字节流（不弹桌面对话框）"""
        try:
            pdf = self._create_pdf()
            self._write_plan_header(pdf, body_info)
            self._write_plan_overview(pdf, plan_data)
            self._write_plan_days(pdf, plan_data)
            out = pdf.output(dest="S")
            if isinstance(out, str):
                return out.encode("latin-1")
            return bytes(out)
        except Exception as e:
            import sys
            print("[Exporter] PDF 生成失败:", e, file=sys.stderr)
            return None

    def export_diet_pdf_bytes(self, diet_data: dict, body_info: dict) -> bytes:
        """服务端导出饮食方案 PDF，返回字节流（不弹桌面对话框）"""
        try:
            pdf = self._create_pdf()
            self._write_diet_header(pdf, body_info)
            self._write_diet_overview(pdf, diet_data)
            self._write_diet_days(pdf, diet_data)
            out = pdf.output(dest="S")
            if isinstance(out, str):
                return out.encode("latin-1")
            return bytes(out)
        except Exception as e:
            import sys
            print("[Exporter] 饮食 PDF 生成失败:", e, file=sys.stderr)
            return None

    # ============================================================
    # PDF 底层
    # ============================================================

    def _create_pdf(self):
        """创建预配置好的 PDF 对象"""
        FPDF = self.fpdf
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=20)

        if self._font_path:
            pdf.add_font("zh", "", self._font_path, uni=True)
            pdf.add_font("zh", "B", self._font_path, uni=True)
            self._font_regular = "zh"
            self._font_bold = "zh"
        else:
            self._font_regular = "Helvetica"
            self._font_bold = "Helvetica"

        pdf.add_page()
        return pdf

    def _ask_save_path(self, label: str, parent_window=None):
        """弹出保存对话框，返回用户选择的路径（仅桌面版调用，服务端用 *_bytes 方法）"""
        from tkinter import filedialog
        now = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"{label}_{now}.pdf"

        filename = filedialog.asksaveasfilename(
            parent=parent_window,
            title=f"导出 {label}",
            defaultextension=".pdf",
            filetypes=[("PDF 文件", "*.pdf"), ("所有文件", "*.*")],
            initialfile=default_name,
        )
        return filename

    # ============================================================
    # 训练计划渲染
    # ============================================================

    def _write_plan_header(self, pdf, body_info: dict):
        """写入报告头部信息"""
        pdf.set_font(self._font_bold, "B", 22)
        pdf.set_text_color(212, 168, 67)  # 金色
        pdf.cell(0, 12, "个人健身训练计划", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(4)

        pdf.set_font(self._font_regular, "", 10)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(0, 6, f"生成日期: {datetime.now().strftime('%Y年%m月%d日 %H:%M')}", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(6)

        # 用户身体数据
        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "身体数据", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.set_line_width(0.5)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        gender = body_info.get("gender", "男")
        height = body_info.get("height", "-")
        weight = body_info.get("weight", "-")
        age = body_info.get("age", "-")
        occupation = body_info.get("occupation") or "-"
        activity = body_info.get("activity_level") or "-"

        info_items = [
            f"身高: {height} cm",
            f"体重: {weight} kg",
            f"年龄: {age} 岁",
            f"性别: {gender}",
            f"职业: {occupation}",
            f"运动量: {activity}",
        ]

        pdf.set_font(self._font_regular, "", 11)
        pdf.set_text_color(80, 80, 80)
        for item in info_items:
            pdf.cell(0, 7, f"  {item}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    def _write_plan_overview(self, pdf, plan_data: dict):
        """写入计划概览"""
        overview = plan_data.get("overview", {})
        if not overview:
            return

        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "计划概览", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        goal_label = overview.get("goal_label", "-")
        intensity = overview.get("calorie_intensity", overview.get("training_intensity", "-"))
        tdee = overview.get("tdee", "-")
        target = overview.get("target_daily_calories", "-")
        bmi_raw = overview.get("bmi", "-")
        if isinstance(bmi_raw, dict):
            bmi = f"{bmi_raw.get('value', '-')} ({bmi_raw.get('category', '-')})"
        else:
            bmi = f"{bmi_raw}"

        pdf.set_font(self._font_regular, "", 11)
        pdf.set_text_color(80, 80, 80)

        rows = [
            ("训练目标", goal_label),
            ("热量档位", intensity),
            ("BMI", bmi),
            ("每日 TDEE", f"{tdee} kcal"),
            ("目标摄入", f"{target} kcal/天"),
        ]
        for label, value in rows:
            pdf.set_font(self._font_bold, "B", 11)
            pdf.cell(40, 7, f"  {label}:", new_x="RIGHT", new_y="LAST")
            pdf.set_font(self._font_regular, "", 11)
            pdf.cell(0, 7, f" {value}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    def _write_plan_days(self, pdf, plan_data: dict):
        """写入每日训练详情"""
        schedule = plan_data.get("weekly_schedule", plan_data.get("days", []))
        if not schedule:
            return

        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "周训练安排", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        for day in schedule:
            day_name = day.get("weekday", "-")
            title = day.get("title", "")
            tag = day.get("tag", "-")
            duration = day.get("duration", "-")
            is_rest = (tag in ("休息", "休息+柔韧") or not day.get("exercises"))

            # 每天一个区块
            if pdf.get_y() > 235:
                pdf.add_page()

            pdf.set_fill_color(245, 245, 245)
            pdf.set_font(self._font_bold, "B", 12)
            pdf.set_text_color(212, 168, 67)
            header_text = f"  [{day_name}] {title}" if title else f"  {day_name}"
            pdf.cell(0, 8, header_text, new_x="LMARGIN", new_y="NEXT", fill=True)
            pdf.ln(1)

            pdf.set_font(self._font_regular, "", 9)
            pdf.set_text_color(120, 120, 120)
            pdf.cell(0, 6, f"  类型: {tag}  |  时长: {duration}", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)

            if is_rest:
                note = day.get("note", "建议散步或轻度拉伸")
                pdf.set_font(self._font_regular, "", 10)
                pdf.set_text_color(100, 100, 100)
                pdf.cell(0, 7, f"  休息日 — {note}", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(4)
                continue

            # 热身
            warmup = day.get("warmup", "")
            if warmup:
                pdf.set_font(self._font_bold, "B", 10)
                pdf.set_text_color(100, 100, 100)
                pdf.cell(0, 6, f"  热身: {warmup}", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1)

            exercises = day.get("exercises", [])
            if exercises:
                col_widths = [8, 60, 48, 42, 32]
                headers = ["", "训练项目", "组数", "次数", "组间休息"]

                pdf.set_font(self._font_bold, "B", 10)
                pdf.set_text_color(80, 80, 80)
                pdf.set_fill_color(230, 230, 230)
                for i, h in enumerate(headers):
                    pdf.cell(col_widths[i], 7, h, border=0, fill=True, align="C")
                pdf.ln()

                for idx, ex in enumerate(exercises, 1):
                    name = ex.get("name", "-")
                    sets = ex.get("sets", "-")
                    reps = ex.get("reps", "-")
                    rest = ex.get("rest_seconds", "-")
                    if isinstance(rest, (int, float)):
                        rest = f"{rest}s"

                    pdf.set_font(self._font_regular, "", 10)
                    pdf.set_text_color(100, 100, 100)
                    pdf.cell(col_widths[0], 7, str(idx), align="C")
                    pdf.cell(col_widths[1], 7, f" {name}")
                    pdf.cell(col_widths[2], 7, f"{sets}", align="C")
                    pdf.cell(col_widths[3], 7, f"{reps}", align="C")
                    pdf.cell(col_widths[4], 7, rest, align="C")
                    pdf.ln()
            else:
                pdf.ln(2)

            # 备注
            note = day.get("note", "")
            if note:
                pdf.set_font(self._font_regular, "", 9)
                pdf.set_text_color(120, 120, 120)
                pdf.cell(0, 6, f"  备注: {note}", new_x="LMARGIN", new_y="NEXT")

            pdf.ln(4)

    # ============================================================
    # 饮食方案渲染
    # ============================================================

    def _write_diet_header(self, pdf, body_info: dict):
        """写入饮食报告头部"""
        pdf.set_font(self._font_bold, "B", 22)
        pdf.set_text_color(212, 168, 67)
        pdf.cell(0, 12, "饮食营养方案", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(4)

        pdf.set_font(self._font_regular, "", 10)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(0, 6, f"生成日期: {datetime.now().strftime('%Y年%m月%d日 %H:%M')}", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(6)

        # 用户身体数据
        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "身体数据", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        gender = body_info.get("gender", "男")
        height = body_info.get("height", "-")
        weight = body_info.get("weight", "-")
        age = body_info.get("age", "-")

        info_items = [
            f"身高: {height} cm",
            f"体重: {weight} kg",
            f"年龄: {age} 岁",
            f"性别: {gender}",
        ]

        pdf.set_font(self._font_regular, "", 11)
        pdf.set_text_color(80, 80, 80)
        for item in info_items:
            pdf.cell(0, 7, f"  {item}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    def _write_diet_overview(self, pdf, diet_data: dict):
        """写入饮食概览"""
        target = diet_data.get("target_calories", "-")
        avg_cal = diet_data.get("average_calories", "-")
        goal = diet_data.get("goal", "减脂")
        intensity = diet_data.get("intensity_level", "标准")

        goal_map = {"减脂": "减脂塑形", "增肌": "增肌增重", "维持": "维持体态"}

        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "方案概览", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        pdf.set_font(self._font_regular, "", 11)
        pdf.set_text_color(80, 80, 80)

        rows = [
            ("饮食目标", goal_map.get(goal, goal)),
            ("热量档位", intensity),
            ("目标热量", f"{target} kcal/天"),
            ("日均实际", f"{avg_cal} kcal"),
        ]
        for label, value in rows:
            pdf.set_font(self._font_bold, "B", 11)
            pdf.cell(40, 7, f"  {label}:", new_x="RIGHT", new_y="LAST")
            pdf.set_font(self._font_regular, "", 11)
            pdf.cell(0, 7, f" {value}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        # 宏量素
        macros = diet_data.get("macros_summary", {})
        if macros:
            pdf.set_font(self._font_regular, "", 10)
            pdf.set_text_color(120, 120, 120)
            p = macros.get("protein_g", "-")
            c = macros.get("carbs_g", "-")
            f = macros.get("fat_g", "-")
            pdf.cell(0, 6, f"  日均宏量素: 蛋白质 {p}g | 碳水 {c}g | 脂肪 {f}g", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)

    def _write_diet_days(self, pdf, diet_data: dict):
        """写入每日三餐详情"""
        daily_diets = diet_data.get("daily_diets", [])
        if not daily_diets:
            return

        pdf.set_font(self._font_bold, "B", 13)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 8, "周饮食安排", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(212, 168, 67)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(4)

        for day_diet in daily_diets:
            day_name = day_diet.get("day", "-")
            day_total = day_diet.get("day_total", 0)
            meals = day_diet.get("meals", {})

            if pdf.get_y() > 235:
                pdf.add_page()

            pdf.set_fill_color(245, 245, 245)
            pdf.set_font(self._font_bold, "B", 12)
            pdf.set_text_color(212, 168, 67)
            pdf.cell(0, 8, f"  {day_name}  (全天约 {day_total} kcal)", new_x="LMARGIN", new_y="NEXT", fill=True)
            pdf.ln(3)

            meal_labels = {
                "breakfast": "早餐",
                "lunch": "午餐",
                "dinner": "晚餐",
            }

            for meal_key in ["breakfast", "lunch", "dinner"]:
                meal = meals.get(meal_key)
                if not meal:
                    continue

                meal_name = meal.get("name", meal_labels.get(meal_key, meal_key))
                meal_cal = meal.get("total_calories", 0)

                pdf.set_font(self._font_bold, "B", 10)
                pdf.set_text_color(80, 80, 80)
                pdf.cell(0, 6, f"  {meal_labels.get(meal_key, meal_key)}: {meal_name}  ({meal_cal} kcal)", new_x="LMARGIN", new_y="NEXT")

                items = meal.get("items", [])
                for item in items:
                    food = item.get("food", "-")
                    portion = item.get("portion", "-")
                    cal = item.get("calories", 0)

                    pdf.set_font(self._font_regular, "", 9)
                    pdf.set_text_color(110, 110, 110)
                    pdf.cell(0, 5, f"      {food}  {portion}  ({cal} kcal)", new_x="LMARGIN", new_y="NEXT")

                pdf.ln(2)

            pdf.ln(2)
