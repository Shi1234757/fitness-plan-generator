"""
健身计划生成器 — 训练计划生成引擎
基于用户身体信息计算 BMI/TDEE，生成个性化减脂塑形周训练计划
"""

import json
import math
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DEFICIT_FACTORS, DEFICIT_BOUNDS, MIN_CALORIES, SURPLUS_BY_INTENSITY


class PlanGenerator:
    """训练计划生成器"""

    def __init__(self):
        self._build_exercise_pool()

    # ============================================================
    # 动作池（从数据库构建，确保计划动作均可查询）
    # ============================================================

    # target_muscle → 计划子类 映射表
    MUSCLE_TO_SUBCATEGORY = {
        "股四头肌": "下肢", "臀大肌": "下肢", "腘绳肌": "下肢",
        "小腿": "下肢", "髋屈肌": "下肢", "大腿前侧": "下肢",
        "胸大肌": "上肢推", "三角肌前束": "上肢推",
        "肱三头肌": "上肢推", "三角肌": "上肢推",
        "背阔肌": "上肢拉", "肱二头肌": "上肢拉",
        "三角肌中束": "上肢拉", "三角肌后束": "上肢拉",
        "斜方肌": "上肢拉", "菱形肌": "上肢拉",
        "腹直肌": "核心", "腹斜肌": "核心", "竖脊肌": "核心",
        "核心肌群": "核心",
    }

    # 名称级特例：某些复合动作按功能归类更准确
    NAME_OVERRIDES = {
        "硬拉": "下肢",
        "深蹲": "下肢",
        "保加利亚分腿蹲": "下肢",
        "弓步行走": "下肢",
        "臀桥": "下肢",
    }

    # 下肢肌群优先级最高，复合动作优先归类为下肢
    LOWER_BODY_MUSCLES = {"股四头肌", "臀大肌", "腘绳肌", "小腿", "髋屈肌", "大腿前侧"}

    # 各子类默认的训练参数（减脂用）
    DEFAULT_PARAMS = {
        "下肢":   {"sets": 4, "reps": "12-15", "rest": 60},
        "上肢推": {"sets": 4, "reps": "10-12", "rest": 60},
        "上肢拉": {"sets": 3, "reps": "10-12", "rest": 60},
        "核心":   {"sets": 3, "reps": "15-20", "rest": 45},
    }

    # 各目标的训练参数 (组数 / 次数 / 休息秒)
    PER_GOAL_PARAMS = {
        "减脂": {
            "下肢":   {"sets": 4, "reps": "12-15", "rest": 60},
            "上肢推": {"sets": 4, "reps": "10-12", "rest": 60},
            "上肢拉": {"sets": 3, "reps": "10-12", "rest": 60},
            "核心":   {"sets": 3, "reps": "15-20", "rest": 45},
        },
        "增肌": {
            "下肢":   {"sets": 5, "reps": "6-10", "rest": 90},
            "上肢推": {"sets": 5, "reps": "6-10", "rest": 90},
            "上肢拉": {"sets": 4, "reps": "6-10", "rest": 90},
            "核心":   {"sets": 4, "reps": "10-12", "rest": 60},
        },
        "维持": {
            "下肢":   {"sets": 4, "reps": "10-12", "rest": 60},
            "上肢推": {"sets": 4, "reps": "10-12", "rest": 60},
            "上肢拉": {"sets": 3, "reps": "10-12", "rest": 60},
            "核心":   {"sets": 3, "reps": "12-15", "rest": 60},
        },
    }

    def _classify_strength_exercise(self, name: str, muscle: str) -> Optional[str]:
        """根据动作名和目标肌群判断训练子类"""
        # 1. 名称级特例优先
        if name in self.NAME_OVERRIDES:
            return self.NAME_OVERRIDES[name]

        # 2. 若包含下肢肌群，优先归为下肢
        muscle_set = {m.strip() for m in muscle.replace("，", "、").split("、")}
        if muscle_set & self.LOWER_BODY_MUSCLES:
            return "下肢"

        # 3. 按第一个肌群映射
        first_muscle = muscle.split("、")[0].split("，")[0].strip()
        return self.MUSCLE_TO_SUBCATEGORY.get(first_muscle)

    def set_exercise_library(self, db_exercises: list):
        """从数据库动作库构建动作池，确保计划中的所有动作均可从动作库查询"""
        self._exercise_library = db_exercises  # 保存原始列表供反馈匹配使用
        pool = {
            "力量": {"下肢": [], "上肢推": [], "上肢拉": [], "核心": []},
            "有氧": [],
            "柔韧": [],
        }

        for ex in db_exercises:
            cat = ex.get("category", "")
            name = ex.get("name", "")
            muscle = ex.get("target_muscle", "")

            if cat == "力量":
                sub = self._classify_strength_exercise(name, muscle)
                if sub and pool.get("力量", {}).get(sub) is not None:
                    params = self.DEFAULT_PARAMS.get(sub, {"sets": 3, "reps": "12-15", "rest": 60})
                    pool["力量"][sub].append({
                        "name": name,
                        "target_muscle": muscle,
                        "description": ex.get("description", ""),
                        "safety_tips": ex.get("safety_tips", ""),
                        "category": cat,
                        "video_url": ex.get("video_url", ""),
                        **params,
                    })
            elif cat == "有氧":
                pool["有氧"].append({
                    "name": name, "category": cat,
                    "duration": "4组x30秒" if name in ("波比跳", "高抬腿", "登山跑") else "5分钟",
                    "intensity": "高" if name == "波比跳" else "中高" if name in ("高抬腿", "登山跑") else "中等",
                    "video_url": ex.get("video_url", ""),
                })
            elif cat == "柔韧":
                pool["柔韧"].append({
                    "name": name, "category": cat,
                    "duration": "30秒/每侧" if "侧" in name or "髋" in name else "30秒",
                    "video_url": ex.get("video_url", ""),
                })

        self.pool = pool

    def _build_exercise_pool(self):
        """回退空池（如未调用 set_exercise_library）"""
        self.pool = {
            "力量": {"下肢": [], "上肢推": [], "上肢拉": [], "核心": []},
            "有氧": [],
            "柔韧": [],
        }
        self._exercise_library = []  # 默认空动作库，避免属性缺失

    @staticmethod
    def calculate_bmi(weight_kg: float, height_cm: float) -> Dict:
        """计算 BMI 及体重分类"""
        height_m = height_cm / 100
        bmi = round(weight_kg / (height_m ** 2), 1)

        if bmi < 18.5:
            category, advice = "偏瘦", "建议适当增加热量摄入，增肌为主"
        elif bmi < 24.0:
            category, advice = "标准", "体重在健康范围，适合减脂塑形"
        elif bmi < 28.0:
            category, advice = "偏重", "适合进行减脂训练，控制饮食热量"
        else:
            category, advice = "肥胖", "建议以减脂为优先目标，配合饮食管理"

        return {"value": bmi, "category": category, "advice": advice}

    @staticmethod
    def calculate_deficit(weight_kg: float, deficit_level: str = "标准") -> int:
        """按体重百分比计算热量缺口：缺口 = 体重(kg) × 档位系数，再限制安全范围"""
        factor = DEFICIT_FACTORS.get(deficit_level, DEFICIT_FACTORS["标准"])
        low, high = DEFICIT_BOUNDS.get(deficit_level, DEFICIT_BOUNDS["标准"])
        return min(max(round(weight_kg * factor), low), high)

    @staticmethod
    def calculate_tdee(weight_kg: float, height_cm: float, age: int,
                       gender: str = "男",
                       activity_level: str = "轻度活动",
                       deficit_level: str = "标准",
                       goal: str = "减脂",
                       intensity_level: str = None) -> Dict:
        """使用 Mifflin-St Jeor 公式计算每日总能量消耗

        goal + intensity_level 决定最终目标热量:
        - 减脂: TDEE - 缺口（按强度档位）
        - 增肌: TDEE + 盈余（按强度档位）
        - 维持: TDEE（保持不变）
        """
        # 向后兼容：如未传 intensity_level，使用 deficit_level
        if intensity_level is None:
            intensity_level = deficit_level

        # 计算 BMR（Mifflin-St Jeor，男/女公式不同）
        if gender == "女":
            bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age - 161
        else:
            bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + 5

        # 活动系数
        activity_multipliers = {
            "久坐不动": 1.2,
            "轻度活动": 1.375,
            "中度活动": 1.55,
            "高度活跃": 1.725,
            "极度活跃": 1.9,
        }
        multiplier = activity_multipliers.get(activity_level, 1.2)
        tdee = round(bmr * multiplier)

        # 根据目标+强度计算调整
        if goal == "增肌":
            surplus = SURPLUS_BY_INTENSITY.get(intensity_level, 400)
            target = max(MIN_CALORIES, tdee + surplus)
            return {
                "bmr": round(bmr), "tdee": tdee,
                "activity_multiplier": multiplier,
                "goal": goal, "intensity_level": intensity_level,
                "surplus": surplus,
                "target_calories": target,
            }
        elif goal == "维持":
            return {
                "bmr": round(bmr), "tdee": tdee,
                "activity_multiplier": multiplier,
                "goal": goal, "intensity_level": intensity_level,
                "target_calories": tdee,
            }
        else:
            # 减脂：按体重百分比计算缺口
            deficit = PlanGenerator.calculate_deficit(weight_kg, intensity_level)
            target = max(MIN_CALORIES, round(tdee - deficit))
            return {
                "bmr": round(bmr), "tdee": tdee,
                "activity_multiplier": multiplier,
                "deficit_level": intensity_level, "intensity_level": intensity_level,
                "deficit": deficit,
                "goal": goal,
                "target_calories": target,
            }

    # ============================================================
    # 生成周训练计划
    # ============================================================

    def generate_weekly_plan(self, body_info: Dict, user_feedback: str = None) -> Dict:
        """
        根据身体信息生成 4 周训练计划（每周递进微调）
        body_info: {height, weight, age, gender, occupation, activity_level, deficit_level, goal}
        user_feedback: 用户反馈/修改建议文本，用于关键词匹配调整计划
        """
        height = body_info.get("height", 170)
        weight = body_info.get("weight", 70)
        age = body_info.get("age", 25)
        activity = body_info.get("activity_level", "轻度活动")
        goal = body_info.get("goal", "减脂")

        # 记录当前目标，_pick 方法会用到
        self._current_goal = goal

        bmi = self.calculate_bmi(weight, height)
        # 从数据库读取 intensity_level（强度档位：温和/标准/激进）
        cal_intensity = body_info.get("intensity_level", body_info.get("deficit_level", "标准"))
        tdee_data = self.calculate_tdee(
            weight, height, age,
            body_info.get("gender", "男"),
            activity,
            body_info.get("deficit_level", "标准"),
            goal,
            intensity_level=cal_intensity,
        )

        # 根据活动量和体重确定训练方案强度（入门/初级/进阶，与热量档位不同）
        training_intensity = self._determine_intensity(activity, bmi["value"])

        # 生成 1 周基础模板
        base_week = self._build_daily_plans(training_intensity, goal)

        # 应用用户反馈调整
        if user_feedback:
            base_week = self._apply_feedback(base_week, user_feedback, goal)
            # 反馈可能影响强度描述，更新 overview 中的强度
            if "加强" in user_feedback or "再难点" in user_feedback or "提高强度" in user_feedback:
                intensity_map = {"入门": "初级", "初级": "进阶", "进阶": "进阶"}
                training_intensity = intensity_map.get(training_intensity, training_intensity)
            elif "太累" in user_feedback or "轻松点" in user_feedback or "降低强度" in user_feedback:
                intensity_map = {"进阶": "初级", "初级": "入门", "入门": "入门"}
                training_intensity = intensity_map.get(training_intensity, training_intensity)

        # 扩展为 4 周递进计划
        all_days = self._expand_to_4_weeks(base_week, goal, training_intensity)

        # 目标中文描述
        goal_labels = {"减脂": "减脂塑形", "增肌": "增肌增重", "维持": "维持体型"}

        # 计算 4 周日历期间（从当前周一开始）
        today = datetime.now().date()
        monday = today - timedelta(days=today.weekday())
        end_sunday = monday + timedelta(days=27)

        # 组装完整计划
        start_date = datetime.now()
        plan = {
            "generated_at": start_date.strftime("%Y-%m-%d %H:%M:%S"),
            "overview": {
                "bmi": bmi,
                "bmr": tdee_data["bmr"],
                "tdee": tdee_data["tdee"],
                "goal": goal,
                "goal_label": goal_labels.get(goal, goal),
                "target_daily_calories": tdee_data["target_calories"],
                "training_intensity": training_intensity,
                "calorie_intensity": cal_intensity,
                "duration_weeks": 4,
                "calendar_start": monday.isoformat(),
                "calendar_end": end_sunday.isoformat(),
                "note": self._get_goal_note(goal),
            },
            "weekly_schedule": all_days,
            "daily_reminder": self._get_daily_reminder(goal),
        }

        # 保留减脂相关字段（如有）以兼容旧代码
        if goal == "减脂":
            plan["overview"]["deficit_level"] = tdee_data.get("deficit_level", "标准")
            plan["overview"]["deficit"] = tdee_data.get("deficit", 0)
        else:
            plan["overview"]["surplus"] = tdee_data.get("surplus", 0)

        return plan

    def _determine_intensity(self, activity: str, bmi: float) -> str:
        """根据活动量和 BMI 确定训练强度级别"""
        if activity in ["久坐不动", "轻度活动"]:
            if bmi >= 24:
                return "初级"
            return "入门"
        elif activity in ["中度活动"]:
            if bmi >= 24:
                return "进阶"
            return "初级"
        else:
            return "进阶"

    def _build_daily_plans(self, intensity: str, goal: str = "减脂") -> List[Dict]:
        """构建7天训练计划（根据目标选择模板）"""
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

        if goal == "增肌":
            templates = self._muscle_gain_templates()
        elif goal == "维持":
            templates = self._maintenance_templates()
        else:
            templates = self._fat_loss_templates()

        schedule = templates.get(intensity, templates.get("入门", []))
        for i, day in enumerate(schedule):
            day["weekday"] = weekdays[i]
        return schedule

    def _apply_feedback(self, base_week: List[Dict], feedback: str,
                        goal: str) -> List[Dict]:
        """根据用户反馈关键词调整训练计划"""
        import copy
        adjusted = copy.deepcopy(base_week)

        # 1. 替换某项运动：游泳 / 跑步 / 骑行 / 跳绳 / 瑜伽
        sport_replacements = {
            "游泳": ("有氧", "游泳", "游泳 30-45 分钟，中等强度"),
            "骑行": ("有氧", "户外骑行", "骑行 40-50 分钟，保持中等踏频"),
            "跳绳": ("有氧", "跳绳", "跳绳 20-30 分钟，分组完成"),
            "瑜伽": ("休息+柔韧", "瑜伽拉伸", "瑜伽拉伸 40 分钟，放松全身"),
        }
        for keyword, (tag, name, note) in sport_replacements.items():
            if keyword in feedback:
                # 找到第一个有氧或休息日，替换为该运动
                for day in adjusted:
                    if day.get("tag") in ("有氧", "休息", "休息+柔韧"):
                        day["type"] = tag
                        day["tag"] = tag
                        day["exercises"] = [{
                            "name": name, "sets": 1, "reps": "1 组",
                            "rest_seconds": 0, "duration": "40 分钟",
                            "note": note,
                        }]
                        day["note"] = f"根据你的偏好：{note}"
                        break

        # 2. 降低强度：太累 / 轻松点
        if any(k in feedback for k in ("太累", "轻松点", "降低强度", "简单点")):
            for day in adjusted:
                for ex in day.get("exercises", []):
                    if isinstance(ex.get("sets"), (int, float)):
                        ex["sets"] = max(1, int(ex["sets"]) - 1)
                    elif isinstance(ex.get("sets"), str):
                        nums = [int(w) for w in ex["sets"].split("~")[0].split("-") if w.isdigit()]
                        if nums:
                            ex["sets"] = str(max(1, nums[0] - 1)) + (" 组" if not str(nums[0]).endswith("组") else "")
                if day.get("tag") == "力量+有氧":
                    day["tag"] = "力量"
                    day["type"] = "力量"

        # 3. 提高强度：加强 / 再难一点
        if any(k in feedback for k in ("加强", "再难点", "提高强度", "加量")):
            for day in adjusted:
                for ex in day.get("exercises", []):
                    if isinstance(ex.get("sets"), (int, float)):
                        ex["sets"] = min(6, int(ex["sets"]) + 1)
                    elif isinstance(ex.get("sets"), str):
                        nums = [int(w) for w in ex["sets"].split("~")[0].split("-") if w.isdigit()]
                        if nums:
                            ex["sets"] = str(min(6, nums[0] + 1)) + " 组"

        # 4. 偏好器械：哑铃 / 杠铃 / 自重 / 弹力带
        equipment_prefs = {"哑铃": "哑铃", "杠铃": "杠铃", "自重": "自重", "徒手": "自重", "弹力带": "弹力带"}
        for keyword, equip in equipment_prefs.items():
            if keyword in feedback:
                # 在力量日中优先选择含该器械关键词的动作
                for day in adjusted:
                    if day.get("tag") in ("力量", "力量+有氧"):
                        for ex in day.get("exercises", []):
                            # 尝试从动作库中找对应器械的替代动作
                            alt = self._find_alternative_exercise(ex.get("name", ""), equip)
                            if alt:
                                ex["name"] = alt["name"]
                                if "note" in alt:
                                    ex["note"] = alt["note"]
                break  # 只应用第一个匹配的器械偏好

        # 5. 指定肌群：多练背 / 多练胸 / 多练腿 / 多练手臂
        muscle_keywords = {
            "背": "背部", "胸": "胸部", "腿": "腿部",
            "肩": "肩部", "手臂": "手臂", "核心": "核心", "腹": "核心",
        }
        for keyword, muscle in muscle_keywords.items():
            if f"多练{keyword}" in feedback or f"加强{keyword}" in feedback or f"练{keyword}" in feedback:
                # 在力量日中增加该肌群比例
                for day in adjusted:
                    if day.get("tag") in ("力量", "力量+有氧"):
                        for ex in day.get("exercises", []):
                            alt = self._find_exercise_by_muscle(muscle)
                            if alt:
                                ex["name"] = alt["name"]
                                if "note" in alt:
                                    ex["note"] = alt.get("note", ex.get("note", ""))
                                break

        # 6. 排除运动：不想跑步 / 别跑 / 不要
        if any(k in feedback for k in ("不想跑", "别跑", "不要跑", "别跑步")):
            for day in adjusted:
                for ex in day.get("exercises", []):
                    if "跑" in ex.get("name", ""):
                        alt = self._find_alternative_exercise(ex["name"], exclude="跑")
                        if alt:
                            ex["name"] = alt["name"]
                            ex["note"] = alt.get("note", ex.get("note", ""))

        # 7. 某天想休息
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        for wd in weekdays:
            if f"{wd}休息" in feedback or f"{wd}想休息" in feedback:
                idx = weekdays.index(wd)
                if idx < len(adjusted):
                    adjusted[idx] = {
                        "type": "休息", "tag": "休息",
                        "weekday": wd, "exercises": [],
                        "note": "根据你的要求调整为休息日"
                    }

        # 8. 训练日结构重组（关键词兜底，复杂语义仍建议使用 LLM）
        def _first_strength_idx(skip_indices=None):
            skip = skip_indices or set()
            for i, day in enumerate(adjusted):
                if i in skip:
                    continue
                day_type = day.get("type") or day.get("tag", "")
                if day_type in ("力量", "力量+有氧", "力量+柔韧"):
                    return i
            return None

        used_indices = set()

        # 胸背一起练
        if any(k in feedback for k in ["胸背", "胸和背", "胸、背", "胸与背"]):
            idx = _first_strength_idx()
            if idx is not None:
                adjusted[idx] = {
                    "type": "力量", "tag": "胸背训练日", "weekday": weekdays[idx],
                    "title": "胸背力量训练", "duration": "45-60分钟",
                    "exercises": self._build_muscle_day(["胸", "背"], count=5),
                    "note": "根据你的要求：胸和背部一起训练"
                }
                used_indices.add(idx)

        # 肩腹一起练
        if any(k in feedback for k in ["肩腹", "肩和腹", "肩、腹", "肩部腹部", "肩与腹"]):
            idx = _first_strength_idx(used_indices)
            if idx is not None:
                adjusted[idx] = {
                    "type": "力量", "tag": "肩腹训练日", "weekday": weekdays[idx],
                    "title": "肩腹力量训练", "duration": "45-60分钟",
                    "exercises": self._build_muscle_day(["肩", "腹"], count=5),
                    "note": "根据你的要求：肩部和腹部一起训练"
                }
                used_indices.add(idx)

        # 腿部单独一天
        if any(k in feedback for k in ["腿部", "练腿", "腿日", "下肢"]):
            idx = _first_strength_idx(used_indices)
            if idx is not None:
                adjusted[idx] = {
                    "type": "力量", "tag": "腿部训练日", "weekday": weekdays[idx],
                    "title": "腿部力量训练", "duration": "45-60分钟",
                    "exercises": self._build_muscle_day(["腿", "下肢"], count=5),
                    "note": "根据你的要求：腿部单独一天训练"
                }
                used_indices.add(idx)

        # 加入游泳
        if "游泳" in feedback:
            swim_set = False
            for i, day in enumerate(adjusted):
                if i in used_indices:
                    continue
                day_type = day.get("type") or day.get("tag", "")
                if day_type in ("有氧", "休息", "力量+有氧"):
                    adjusted[i] = {
                        "type": "有氧", "tag": "游泳有氧", "weekday": weekdays[i],
                        "title": "游泳有氧训练", "duration": "30-45分钟",
                        "exercises": [{
                            "name": "游泳", "sets": 1, "reps": "持续",
                            "duration": "30-45分钟", "rest_seconds": 0,
                            "note": "根据你的要求加入游泳"
                        }],
                        "note": "根据你的要求：加入游泳训练"
                    }
                    swim_set = True
                    break
            if not swim_set:
                # 如果没有合适的日子，替换最后一个休息日或插入到周日
                for i in range(len(adjusted) - 1, -1, -1):
                    day_type = adjusted[i].get("type") or adjusted[i].get("tag", "")
                    if day_type == "休息":
                        adjusted[i] = {
                            "type": "有氧", "tag": "游泳有氧", "weekday": weekdays[i],
                            "title": "游泳有氧训练", "duration": "30-45分钟",
                            "exercises": [{
                                "name": "游泳", "sets": 1, "reps": "持续",
                                "duration": "30-45分钟", "rest_seconds": 0,
                                "note": "根据你的要求加入游泳"
                            }],
                            "note": "根据你的要求：加入游泳训练"
                        }
                        break

        return adjusted

    def _find_alternative_exercise(self, current_name: str, equip: str = "",
                                    exclude: str = "") -> Optional[Dict]:
        """从动作库中查找替代动作"""
        if not self._exercise_library:
            return None
        for ex in self._exercise_library:
            name = ex.get("name", "")
            if equip and equip in name and current_name not in name:
                return {"name": name, "note": f"替换为 {equip} 训练"}
            if exclude and exclude not in name and name != current_name:
                cat = ex.get("category", "")
                cur_cat = None
                for lib_ex in self._exercise_library:
                    if lib_ex.get("name") == current_name:
                        cur_cat = lib_ex.get("category")
                        break
                if cur_cat and ex.get("category") == cur_cat:
                    return {"name": name, "note": f"替换为：{name}"}
        return None

    def _find_exercise_by_muscle(self, muscle: str) -> Optional[Dict]:
        """从动作库中按目标肌群查找动作"""
        if not self._exercise_library:
            return None
        for ex in self._exercise_library:
            name = ex.get("name", "")
            target = ex.get("target", "") or ex.get("target_muscle", "")
            if muscle in name or muscle in target:
                return {"name": name, "note": f"重点训练{muscle}"}
        return None

    def _find_exercises_by_muscle(self, muscle: str, limit: int = 3,
                                   exclude: Optional[set] = None) -> List[Dict]:
        """从动作库中按目标肌群查找多个动作"""
        if not self._exercise_library:
            return []
        exclude = exclude or set()
        result = []
        for ex in self._exercise_library:
            name = ex.get("name", "")
            target = ex.get("target", "") or ex.get("target_muscle", "")
            if muscle in name or muscle in target:
                if name not in exclude:
                    result.append({"name": name, "note": f"重点训练{muscle}"})
                    if len(result) >= limit:
                        break
        return result

    def _build_muscle_day(self, muscles: List[str], count: int = 5) -> List[Dict]:
        """根据肌群列表构建一天的训练动作"""
        result = []
        seen = set()
        for muscle in muscles:
            found = self._find_exercises_by_muscle(muscle, limit=3, exclude=seen)
            for ex in found:
                if len(result) >= count:
                    break
                name = ex["name"]
                if name in seen:
                    continue
                seen.add(name)
                result.append({
                    "name": name,
                    "sets": 4,
                    "reps": "10-12",
                    "rest_seconds": 60,
                    "note": ex.get("note", f"重点训练{muscle}")
                })
            if len(result) >= count:
                break
        return result

    def _expand_to_4_weeks(self, base_week: List[Dict], goal: str,
                           intensity: str) -> List[Dict]:
        """将 1 周基础模板扩展为 4 周递进计划，每周微调

        递进策略：
        - 第 1 周：基础模板（适应期）
        - 第 2 周：力量日 +1 组/动作，有氧时长 +15-20%
        - 第 3 周：强调大重量低次数（组数不变，次数降低 2-4），有氧加间歇冲刺
        - 第 4 周：轻度减载（恢复到第 1-2 周水平），强调恢复与拉伸
        """
        import re

        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        # 每周的状态描述
        week_notes = {
            1: "适应期 — 熟悉动作模式，建立训练习惯",
            2: "进阶期 — 增加训练容量，挑战更多组数",
            3: "冲刺期 — 加大负重强度，突破舒适区",
            4: "恢复周 — 适度减载，巩固成果，主动恢复",
        }

        def _parse_sets(value):
            """兼容 int 和 'X 组' 字符串"""
            if isinstance(value, int):
                return value
            if isinstance(value, str):
                digits = re.findall(r'\d+', value)
                if digits:
                    return int(digits[0])
            return 3

        all_days = []
        for week_num in range(1, 5):
            for i, day in enumerate(base_week):
                cloned = json.loads(json.dumps(day))
                # 标记所属周
                cloned["week"] = week_num
                cloned["week_note"] = week_notes.get(week_num, "")

                # 仅对力量和有氧日做递进
                tag = cloned.get("tag", "")
                exercises = cloned.get("exercises", [])
                is_rest = (tag == "休息" or tag == "休息+柔韧")

                if not is_rest and exercises:
                    if week_num == 2:
                        # 力量日：每个动作加 1 组
                        for ex in exercises:
                            sets_num = _parse_sets(ex.get("sets", 3))
                            ex["sets"] = f"{sets_num + 1} 组"

                            # 有氧类动作时长 +20%
                            reps_str = ex.get("reps", "")
                            if "分钟" in reps_str:
                                digits = re.findall(r'\d+', reps_str)
                                if digits:
                                    mins = int(digits[0])
                                    ex["reps"] = f"{mins + max(5, mins // 5)} 分钟"
                        cloned["note"] = (cloned.get("note", "").rstrip()
                                          + " | 本周加量，挑战自己！")

                    elif week_num == 3:
                        # 力量日：降低次数（模拟加重），组数不变
                        for ex in exercises:
                            reps_str = ex.get("reps", "")
                            if "分钟" in reps_str:
                                # 有氧加高强度间歇
                                digits = re.findall(r'\d+', reps_str)
                                if digits:
                                    mins = int(digits[0])
                                    ex["reps"] = f"{mins + 5} 分钟（含间歇冲刺）"
                            else:
                                # 力量动作，降低 reps 范围
                                m = re.findall(r'\d+', reps_str)
                                if m:
                                    ex["reps"] = f"{max(6, int(m[0]) - 2)}-{max(8, int(m[-1]) - 2)} 次"
                                else:
                                    ex["reps"] = f"{reps_str}（加重）"
                        cloned["note"] = (cloned.get("note", "").rstrip()
                                          + " | 本周冲刺，推高强度！")

                    elif week_num == 4:
                        # 恢复周：强度恢复到第 1-2 周水平
                        for ex in exercises:
                            base_sets = _parse_sets(ex.get("sets", 3))
                            # 比基础多 0-1 组即可（基础 sets + 1，但不超过基础）
                            ex["sets"] = f"{max(2, base_sets)} 组"
                        cloned["note"] = (cloned.get("note", "").rstrip()
                                          + " | 恢复周，感受身体变化")

                # 设置星期名称（第 1 周的模板已设置；后续周复用）
                cloned["weekday"] = weekdays[i]
                cloned["day_index"] = (week_num - 1) * 7 + i

                # 计算色标 color（供模板 cal-{{ d.color }} 渲染）
                _tag = cloned.get("tag", "") or cloned.get("type", "")
                if "力量+有氧" in _tag or "力量+柔韧" in _tag:
                    cloned["color"] = "mixed"
                elif _tag == "有氧":
                    cloned["color"] = "cardio"
                elif _tag == "力量":
                    cloned["color"] = "strength"
                else:
                    cloned["color"] = "rest"

                all_days.append(cloned)

        return all_days

    def _fat_loss_templates(self) -> Dict[str, List[Dict]]:
        """减脂训练模板（现行逻辑）"""
        return {
            "入门": [
                self._make_day("全身适应性训练", "力量+有氧", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "上肢推", count=1),
                    self._pick("力量", "核心", count=1),
                ], "加10分钟快走热身"),
                self._make_day("低强度有氧日", "有氧", [], "快走30分钟或跳绳10分钟"),
                self._make_day("休息日", "休息", [], "轻度拉伸放松"),
                self._make_day("全身训练", "力量+有氧", [
                    self._pick("力量", "上肢拉", count=1),
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "核心", count=1),
                ], "训练后拉伸10分钟"),
                self._make_day("有氧燃脂日", "有氧", [], "开合跳+高抬腿+跳绳，共20分钟"),
                self._make_day("休息日", "休息", [], "今天好好休息，保证睡眠"),
                self._make_day("全身训练+拉伸", "力量+柔韧", [
                    self._pick("力量", "上肢推", count=1),
                    self._pick("力量", "下肢", count=1),
                    self._pick("力量", "核心", count=2),
                ], "训练后全面拉伸放松"),
            ],
            "初级": [
                self._make_day("下肢力量日", "力量", [
                    self._pick("力量", "下肢", count=3),
                    self._pick("力量", "核心", count=1),
                ], "加15分钟跳绳热身"),
                self._make_day("上肢推力+有氧", "力量+有氧", [
                    self._pick("力量", "上肢推", count=3),
                ], "加15分钟开合跳有氧"),
                self._make_day("休息或轻度拉伸", "休息", [], "泡沫轴放松或散步30分钟"),
                self._make_day("下肢+核心", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "核心", count=3),
                ], "训练后拉伸10分钟"),
                self._make_day("上肢拉力日", "力量", [
                    self._pick("力量", "上肢拉", count=3),
                ], "加20分钟有氧（可任选）"),
                self._make_day("HIIT燃脂日", "有氧", [], "波比跳+登山跑+高抬腿，循环4组"),
                self._make_day("休息+全面拉伸", "休息+柔韧", [], "今日以拉伸和恢复为主"),
            ],
            "进阶": [
                self._make_day("下肢力量日", "力量", [
                    self._pick("力量", "下肢", count=4),
                    self._pick("力量", "核心", count=2),
                ], "训练前10分钟动态热身"),
                self._make_day("上肢推力日", "力量", [
                    self._pick("力量", "上肢推", count=4),
                    self._pick("力量", "核心", count=2),
                ], "训练后15分钟HIIT"),
                self._make_day("有氧燃脂日", "有氧", [], "跳绳20分钟 + 高抬腿+开合跳各4组"),
                self._make_day("上肢拉力日", "力量", [
                    self._pick("力量", "上肢拉", count=4),
                    self._pick("力量", "核心", count=2),
                ], "训练后拉伸放松"),
                self._make_day("下肢+有氧", "力量+有氧", [
                    self._pick("力量", "下肢", count=3),
                ], "加20分钟有氧燃脂"),
                self._make_day("全身HIIT", "力量+有氧", [
                    self._pick("力量", "上肢推", count=2),
                    self._pick("力量", "上肢拉", count=2),
                    self._pick("力量", "核心", count=2),
                ], "以循环方式完成，减少组间休息"),
                self._make_day("休息+全面拉伸", "休息+柔韧", [], "充分休息，泡沫轴放松"),
            ],
        }

    def _muscle_gain_templates(self) -> Dict[str, List[Dict]]:
        """增肌训练模板：低次数、大重量、多组数、以力量分化为核心"""
        return {
            "入门": [
                self._make_day("全身力量训练", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "上肢推", count=2),
                    self._pick("力量", "上肢拉", count=1),
                    self._pick("力量", "核心", count=1),
                ], "注意动作质量，控制离心收缩"),
                self._make_day("休息日", "休息", [], "肌蛋白合成高峰期，充分休息"),
                self._make_day("全身力量训练", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "上肢推", count=1),
                    self._pick("力量", "上肢拉", count=2),
                    self._pick("力量", "核心", count=1),
                ], "每组做到力竭前1-2次停止"),
                self._make_day("轻度有氧恢复", "有氧", [], "慢走20分钟，促进血液循环"),
                self._make_day("全身力量训练", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "上肢推", count=2),
                    self._pick("力量", "上肢拉", count=1),
                    self._pick("力量", "核心", count=2),
                ], "本周第三次训练，可尝试加2.5kg"),
                self._make_day("休息+拉伸", "休息+柔韧", [], "主动拉伸恢复"),
                self._make_day("休息日", "休息", [], "完全休息，保证高蛋白饮食"),
            ],
            "初级": [
                self._make_day("下肢力量日(A)", "力量", [
                    self._pick("力量", "下肢", count=4),
                    self._pick("力量", "核心", count=1),
                ], "以深蹲/硬拉等复合动作为主，大重量"),
                self._make_day("上肢推力日", "力量", [
                    self._pick("力量", "上肢推", count=4),
                    self._pick("力量", "核心", count=2),
                ], "卧推/推举等推力动作"),
                self._make_day("休息日", "休息", [], "保证充足睡眠和蛋白质摄入"),
                self._make_day("下肢力量日(B)", "力量", [
                    self._pick("力量", "下肢", count=3),
                    self._pick("力量", "核心", count=2),
                ], "侧重单腿训练和辅助动作"),
                self._make_day("上肢拉力日", "力量", [
                    self._pick("力量", "上肢拉", count=4),
                    self._pick("力量", "核心", count=2),
                ], "引体/划船等拉力动作"),
                self._make_day("轻度有氧", "有氧", [], "慢走或骑行20分钟，不做高强度"),
                self._make_day("休息+拉伸", "休息+柔韧", [], "全面拉伸，泡沫轴放松"),
            ],
            "进阶": [
                self._make_day("下肢力量日(大重量)", "力量", [
                    self._pick("力量", "下肢", count=5),
                    self._pick("力量", "核心", count=2),
                ], "主项用5×5模式，辅助项8-10次"),
                self._make_day("上肢推力日", "力量", [
                    self._pick("力量", "上肢推", count=5),
                    self._pick("力量", "核心", count=2),
                ], "卧推主项5×5，辅项8-12次"),
                self._make_day("上肢拉力日", "力量", [
                    self._pick("力量", "上肢拉", count=5),
                    self._pick("力量", "核心", count=2),
                ], "引体/划船为主，强化背部厚度"),
                self._make_day("休息日", "休息", [], "主动恢复：散步+轻度拉伸"),
                self._make_day("下肢力量日(容量)", "力量", [
                    self._pick("力量", "下肢", count=4),
                    self._pick("力量", "核心", count=2),
                ], "中等重量高容量，侧重泵感"),
                self._make_day("上肢推拉组合", "力量", [
                    self._pick("力量", "上肢推", count=3),
                    self._pick("力量", "上肢拉", count=3),
                    self._pick("力量", "核心", count=2),
                ], "推拉超级组：推力做完立刻做拉力"),
                self._make_day("休息+拉伸", "休息+柔韧", [], "完全休息，本周第二轮循环开始"),
            ],
        }

    def _maintenance_templates(self) -> Dict[str, List[Dict]]:
        """维持训练模板：均衡全面，保持现有体型"""
        return {
            "入门": [
                self._make_day("全身训练", "力量", [
                    self._pick("力量", "下肢", count=1),
                    self._pick("力量", "上肢推", count=1),
                    self._pick("力量", "上肢拉", count=1),
                    self._pick("力量", "核心", count=1),
                ], "保持动作标准，中等强度"),
                self._make_day("有氧日", "有氧", [], "快走/慢跑30分钟"),
                self._make_day("休息日", "休息", [], "今天放松休息"),
                self._make_day("全身训练", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "上肢推", count=1),
                    self._pick("力量", "核心", count=2),
                ], "训练后拉伸10分钟"),
                self._make_day("休息日", "休息", [], "轻度拉伸"),
                self._make_day("有氧+柔韧", "有氧+柔韧", [], "快走20分钟 + 全身拉伸"),
                self._make_day("休息日", "休息", [], "享受休息日"),
            ],
            "初级": [
                self._make_day("下肢力量", "力量", [
                    self._pick("力量", "下肢", count=3),
                    self._pick("力量", "核心", count=1),
                ], "保持力量水平，注重动作质量"),
                self._make_day("上肢推力", "力量", [
                    self._pick("力量", "上肢推", count=3),
                    self._pick("力量", "核心", count=1),
                ], "中等重量，控制节奏"),
                self._make_day("休息日", "休息", [], "散步或轻度活动"),
                self._make_day("上肢拉力", "力量", [
                    self._pick("力量", "上肢拉", count=3),
                    self._pick("力量", "核心", count=1),
                ], "保持背部力量"),
                self._make_day("有氧燃脂", "有氧", [], "HIIT 20分钟或慢跑30分钟"),
                self._make_day("下肢+核心", "力量", [
                    self._pick("力量", "下肢", count=2),
                    self._pick("力量", "核心", count=3),
                ], "中等强度维持训练"),
                self._make_day("休息+拉伸", "休息+柔韧", [], "全面拉伸恢复"),
            ],
            "进阶": [
                self._make_day("下肢力量", "力量", [
                    self._pick("力量", "下肢", count=4),
                    self._pick("力量", "核心", count=2),
                ], "维持力量水平的大重量训练"),
                self._make_day("上肢推力", "力量", [
                    self._pick("力量", "上肢推", count=4),
                    self._pick("力量", "核心", count=2),
                ], "以维持围度为目标"),
                self._make_day("有氧日", "有氧", [], "慢跑30分钟或骑行40分钟"),
                self._make_day("上肢拉力", "力量", [
                    self._pick("力量", "上肢拉", count=4),
                    self._pick("力量", "核心", count=2),
                ], "引体/划船等复合动作为主"),
                self._make_day("下肢+核心", "力量", [
                    self._pick("力量", "下肢", count=3),
                    self._pick("力量", "核心", count=3),
                ], "中等重量高容量"),
                self._make_day("HIIT+拉伸", "有氧+柔韧", [], "全身HIIT 15分钟 + 拉伸"),
                self._make_day("休息日", "休息", [], "充分休息，保持好状态"),
            ],
        }

    def _make_day(self, title: str, tag: str, exercises: List[Dict],
                  note: str = "", warmup: str = "") -> Dict:
        """构建单日计划"""
        all_exercises = []
        for ex_list in exercises:
            all_exercises.extend(ex_list)

        return {
            "title": title,
            "tag": tag,
            "warmup": warmup or "5分钟动态热身（原地踏步+关节活动）",
            "exercises": all_exercises,
            "note": note or "训练后记得拉伸放松",
            "duration": self._estimate_duration(all_exercises),
        }

    def _pick(self, category: str, subcategory: str, count: int = 1) -> List[Dict]:
        """从动作池中选取指定数量的动作，按当前目标应用训练参数"""
        import random

        available = self.pool.get(category, {}).get(subcategory, [])
        selected = available[: min(count, len(available))]

        goal_params = self.PER_GOAL_PARAMS.get(
            getattr(self, "_current_goal", "减脂"), self.DEFAULT_PARAMS
        ).get(subcategory, {"sets": 3, "reps": "12-15", "rest": 60})

        return [
            {"name": ex["name"], "sets": goal_params["sets"],
             "reps": goal_params["reps"],
             "rest_seconds": goal_params["rest"],
             "group": subcategory,
             "video_url": ex.get("video_url", "")}
            for ex in selected
        ]

    def _estimate_duration(self, exercises: List[Dict]) -> str:
        """估算训练时长"""
        if not exercises:
            return "30-40分钟"
        total_min = sum(ex.get("sets", 3) * 1.5 for ex in exercises)
        if total_min < 20:
            return "30-40分钟"
        elif total_min < 35:
            return "45-60分钟"
        else:
            return "60-75分钟"

    def _get_goal_note(self, goal: str) -> str:
        """根据目标返回计划说明"""
        notes = {
            "减脂": "本计划为4周减脂循环方案，每周逐步增加有氧强度与训练容量。配合饮食热量缺口效果更佳。",
            "增肌": "本计划为4周增肌循环方案，以渐进负荷为原则，建议每周尝试增加2.5-5kg重量。配合高蛋白饮食和充足睡眠。",
            "维持": "本计划为4周维持循环方案，保持训练频率与强度，热量摄入与消耗持平。定期评估体型变化。",
        }
        return notes.get(goal, notes["减脂"])

    def _get_daily_reminder(self, goal: str = "减脂") -> str:
        """每日提醒"""
        base = (
            "每日提醒:\n"
            "1. 训练前务必热身5-10分钟，避免受伤\n"
            "2. 保证每天饮水 1.5-2 升\n"
            "3. 保证7-8小时充足睡眠\n"
        )
        tips = {
            "减脂": base + "4. 控制饮食总热量，保持缺口\n5. 身体不适时请暂停训练",
            "增肌": base + "4. 确保每日蛋白质摄入 ≥ 体重×1.6g\n5. 训练后30分钟内补充蛋白质+碳水",
            "维持": base + "4. 保持饮食均衡，不暴饮暴食\n5. 维持训练频率，防止体能下滑",
        }
        return tips.get(goal, tips["减脂"])

    # ============================================================
    # 导出
    # ============================================================

    def to_json(self, plan: Dict) -> str:
        """将计划转为 JSON 字符串，用于存储"""
        return json.dumps(plan, ensure_ascii=False, indent=2)

    def from_json(self, json_str: str) -> Dict:
        """从 JSON 字符串恢复计划"""
        return json.loads(json_str)


# ============================================================
# 快速验证
# ============================================================
if __name__ == "__main__":
    gen = PlanGenerator()

    # 测试三种训练目标
    test_body = {
        "height": 170.0,
        "weight": 75.0,
        "age": 28,
        "gender": "男",
        "occupation": "程序员",
        "activity_level": "轻度活动",
        "deficit_level": "标准",
    }

    for goal in ["减脂", "增肌", "维持"]:
        test_body["goal"] = goal
        plan = gen.generate_weekly_plan(test_body)

        print("=" * 60)
        print(f"[目标] {goal}")
        print(f"[BMI] {plan['overview']['bmi']['value']} ({plan['overview']['bmi']['category']})")
        print(f"[BMR] {plan['overview']['bmr']} kcal")
        print(f"[TDEE] {plan['overview']['tdee']} kcal")
        print(f"[Target] {plan['overview']['target_daily_calories']} kcal/day")
        print(f"[Training] {plan['overview']['training_intensity']}")
        print("=" * 60)

        for day in plan["weekly_schedule"]:
            names = [ex["name"] for ex in day["exercises"]]
            print(f"  [{day['weekday']}] {day['title']} | {names}")
        print()
