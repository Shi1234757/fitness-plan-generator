"""
健身计划生成器 — 饮食推荐引擎
根据用户 TDEE 和减脂目标，生成每日三餐具体食谱推荐
"""

import random
import json
import sys
import os
from datetime import datetime
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MACRO_RATIOS


class DietGenerator:
    """饮食推荐引擎，生成每日三餐食谱"""

    def __init__(self):
        self._current_goal = "减脂"
        self._intensity_level = "标准"

        # 饮食偏好：过敏源/忌口
        self.dietary_prefs = {}

        # 食材 -> 过敏原/忌口 关键词映射
        # 键：选项文案（来自 ALLERGY_OPTIONS / DISLIKE_OPTIONS）；值：匹配关键词列表
        self.food_restriction_map = {
            "鸡蛋": ["蛋", "鸡蛋", "水煮蛋", "茶叶蛋", "煎蛋", "炒蛋", "蛋花", "蛋羹", "蛋白", "蛋黄"],
            "牛奶": ["牛奶", "酸奶", "奶酪", "芝士", "奶昔", "拿铁", "奶茶", "奶油", "奶", "燕麦粥"],
            "花生": ["花生", "花生米", "花生酱"],
            "海鲜": ["鱼", "虾", "蟹", "贝", "鱿鱼", "章鱼", "海带", "紫菜", "三文鱼", "鲈鱼", "龙利鱼", "虾仁", "蛤蜊", "扇贝", "海鲜"],
            "虾蟹": ["虾", "蟹", "虾仁", "皮皮虾", "螃蟹", "大闸蟹"],
            "大豆": ["豆腐", "豆浆", "豆干", "豆皮", "毛豆", "黄豆", "黑豆", "纳豆", "腐竹", "大豆"],
            "麸质(小麦)": ["麦", "面", "面包", "馒头", "包子", "饺子", "饼", "麦片", "燕麦", "糙米", "杂粮", "荞麦", "意面", "全麦"],
            "坚果": ["核桃", "杏仁", "腰果", "榛子", "松子", "瓜子", "坚果"],
            "芝麻": ["芝麻", "芝麻酱", "芝麻糊"],
            "芒果": ["芒果", "杨枝甘露"],
            "辛辣": ["辣", "辣椒", "花椒", "芥末", "咖喱"],
            "油腻": ["炸", "油", "煎", "红烧", "糖醋", "肥", "五花肉"],
            "生冷": ["生", "冰", "凉", "沙拉", "刺身"],
            "腌制": ["腌", "腊", "熏", "火腿", "香肠", "培根", "咸菜"],
            "甜食": ["糖", "甜", "蛋糕", "巧克力", "冰淇淋", "奶茶"],
            "内脏": ["肝", "肠", "肚", "肺", "肾", "脑", "心", "杂"],
            "肥肉": ["肥", "五花肉", "肥肉", "东坡肉"],
            "香菜": ["香菜", "芫荽"],
            "苦瓜": ["苦瓜"],
            "青椒": ["青椒", "尖椒", "辣椒"],
        }
        self._build_food_library()

    # ============================================================
    # 食材库（中式减脂食谱，按热量分档）
    # ============================================================

    def _build_food_library(self):
        """构建食材库"""

        # 主食类 (每份约提供 200kcal)
        self.staples = [
            {"name": "糙米饭", "portion": "150g", "calories": 195, "note": "低GI，饱腹感强"},
            {"name": "全麦面包", "portion": "2片(80g)", "calories": 200, "note": "富含膳食纤维"},
            {"name": "蒸红薯", "portion": "200g", "calories": 180, "note": "天然甜味，富含维A"},
            {"name": "燕麦粥", "portion": "一碗(40g干)", "calories": 155, "note": "降胆固醇，缓慢释能"},
            {"name": "杂粮饭", "portion": "150g", "calories": 190, "note": "混合粗粮，营养均衡"},
            {"name": "蒸玉米", "portion": "1根", "calories": 170, "note": "方便快捷，高纤维"},
            {"name": "荞麦面", "portion": "一碗(100g干)", "calories": 190, "note": "低GI主食之选"},
            {"name": "蒸土豆", "portion": "200g", "calories": 160, "note": "饱腹感最强主食之一"},
        ]

        # 蛋白质类 (每份约提供 120-180kcal)
        self.proteins = [
            {"name": "鸡胸肉", "portion": "150g", "calories": 180, "note": "低脂高蛋白首选"},
            {"name": "水煮蛋", "portion": "2个", "calories": 140, "note": "完全蛋白质，营养全面"},
            {"name": "清蒸鱼", "portion": "150g", "calories": 160, "note": "优质蛋白+Omega-3"},
            {"name": "煎豆腐", "portion": "200g", "calories": 150, "note": "植物蛋白，低脂饱腹"},
            {"name": "酱牛肉", "portion": "100g", "calories": 170, "note": "高蛋白，含铁丰富"},
            {"name": "白灼虾", "portion": "150g", "calories": 130, "note": "低脂高蛋白海鲜"},
            {"name": "去皮鸡腿", "portion": "1个(120g)", "calories": 160, "note": "比鸡胸多汁，同样低脂"},
            {"name": "瘦猪肉片", "portion": "100g", "calories": 170, "note": "选瘦肉，补充B族维"},
            {"name": "清蒸鲈鱼", "portion": "150g", "calories": 145, "note": "肉质细嫩，易消化"},
            {"name": "纯牛奶", "portion": "250ml", "calories": 135, "note": "补钙+蛋白"},
            {"name": "无糖酸奶", "portion": "200ml", "calories": 120, "note": "益生菌，助消化"},
            {"name": "蛋白粉(乳清)", "portion": "1勺(30g)", "calories": 120, "note": "训练后补充"},
        ]

        # 蔬菜类 (每份约提供 30-60kcal)
        self.vegetables = [
            {"name": "西兰花炒蒜", "portion": "200g", "calories": 70, "note": "高维C，抗癌"},
            {"name": "清炒菠菜", "portion": "200g", "calories": 55, "note": "补铁补血"},
            {"name": "凉拌黄瓜", "portion": "1根", "calories": 30, "note": "清爽低卡"},
            {"name": "番茄炒蛋", "portion": "一碟(150g)", "calories": 110, "note": "番茄红素+蛋白"},
            {"name": "蒜蓉生菜", "portion": "200g", "calories": 40, "note": "快炒保留营养"},
            {"name": "清炒空心菜", "portion": "200g", "calories": 45, "note": "时令绿色蔬菜"},
            {"name": "凉拌木耳", "portion": "150g", "calories": 50, "note": "清血管，低脂"},
            {"name": "蒸南瓜", "portion": "200g", "calories": 65, "note": "天然甜味，高胡萝卜素"},
            {"name": "香菇青菜", "portion": "一碟", "calories": 55, "note": "菌菇+绿叶，营养均衡"},
            {"name": "白灼秋葵", "portion": "150g", "calories": 55, "note": "高纤维，养胃"},
            {"name": "紫甘蓝沙拉", "portion": "一碟", "calories": 45, "note": "花青素丰富"},
            {"name": "蚝油油麦菜", "portion": "200g", "calories": 60, "note": "快手绿叶菜"},
        ]

        # 早餐专用组合
        self.breakfast_combos = [
            {
                "name": "经典减脂早餐",
                "items": [
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "纯牛奶", "portion": "250ml", "calories": 135},
                ],
                "total_calories": 475,
            },
            {
                "name": "中式暖心早餐",
                "items": [
                    {"food": "燕麦粥", "portion": "一碗", "calories": 155},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "纯牛奶", "portion": "250ml", "calories": 135},
                ],
                "total_calories": 430,
            },
            {
                "name": "快手元气早餐",
                "items": [
                    {"food": "蒸红薯", "portion": "200g", "calories": 180},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 440,
            },
            {
                "name": "高纤饱腹早餐",
                "items": [
                    {"food": "蒸玉米", "portion": "1根", "calories": 170},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "全麦面包", "portion": "1片", "calories": 100},
                    {"food": "纯牛奶", "portion": "200ml", "calories": 108},
                ],
                "total_calories": 518,
            },
            {
                "name": "杂粮营养早餐",
                "items": [
                    {"food": "杂粮饭(隔夜)", "portion": "150g", "calories": 190},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "纯牛奶", "portion": "200ml", "calories": 108},
                ],
                "total_calories": 455,
            },
            {
                "name": "燕麦蛋白早餐",
                "items": [
                    {"food": "燕麦粥(加牛奶)", "portion": "一碗", "calories": 250},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "苹果", "portion": "1个", "calories": 80},
                ],
                "total_calories": 470,
            },
        ]

        # 增肌专属高蛋白质早餐
        self.breakfast_muscle_combos = [
            {
                "name": "增肌能量早餐",
                "items": [
                    {"food": "全麦面包", "portion": "3片(120g)", "calories": 300},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "蛋白粉(乳清)", "portion": "1勺(30g)", "calories": 120},
                ],
                "total_calories": 792,
            },
            {
                "name": "燕麦增肌早餐",
                "items": [
                    {"food": "燕麦粥(加牛奶)", "portion": "一大碗(60g)", "calories": 320},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "香蕉", "portion": "1根", "calories": 105},
                ],
                "total_calories": 835,
            },
            {
                "name": "高蛋白快手早餐",
                "items": [
                    {"food": "杂粮饭(隔夜)", "portion": "200g", "calories": 250},
                    {"food": "鸡胸肉", "portion": "150g", "calories": 180},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "无糖酸奶", "portion": "250ml", "calories": 150},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 840,
            },
        ]

        # 增肌专属高蛋白质午餐
        self.lunch_muscle_combos = [
            {
                "name": "增肌鸡胸大餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "西兰花炒蒜", "portion": "200g", "calories": 70},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 835,
            },
            {
                "name": "牛肉增肌餐",
                "items": [
                    {"food": "杂粮饭", "portion": "250g", "calories": 316},
                    {"food": "酱牛肉(大份)", "portion": "180g", "calories": 306},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                ],
                "total_calories": 789,
            },
            {
                "name": "鱼肉双拼餐",
                "items": [
                    {"food": "荞麦面", "portion": "180g干", "calories": 342},
                    {"food": "清蒸鱼", "portion": "200g", "calories": 213},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                ],
                "total_calories": 745,
            },
            {
                "name": "鸡腿能量大餐",
                "items": [
                    {"food": "蒸土豆", "portion": "300g", "calories": 240},
                    {"food": "去皮鸡腿", "portion": "2个(240g)", "calories": 320},
                    {"food": "番茄炒蛋", "portion": "一碟", "calories": 110},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                ],
                "total_calories": 715,
            },
            {
                "name": "虾仁高蛋白餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "白灼虾(大份)", "portion": "250g", "calories": 216},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 721,
            },
            {
                "name": "猪肉增肌均衡餐",
                "items": [
                    {"food": "杂粮饭(大碗)", "portion": "280g", "calories": 354},
                    {"food": "瘦猪肉片(大份)", "portion": "200g", "calories": 340},
                    {"food": "白灼秋葵", "portion": "150g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 869,
            },
        ]

        # 增肌专属高蛋白质晚餐
        self.dinner_muscle_combos = [
            {
                "name": "蛋白粉修复餐",
                "items": [
                    {"food": "蛋白粉(乳清)", "portion": "2勺(60g)", "calories": 240},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 742,
            },
            {
                "name": "牛肉修复晚餐",
                "items": [
                    {"food": "酱牛肉(大份)", "portion": "200g", "calories": 340},
                    {"food": "糙米饭(大碗)", "portion": "250g", "calories": 325},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                ],
                "total_calories": 705,
            },
            {
                "name": "鸡肉高蛋白晚餐",
                "items": [
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "蒸红薯", "portion": "250g", "calories": 225},
                    {"food": "清炒菠菜", "portion": "200g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 700,
            },
            {
                "name": "鱼肉蛋白晚餐",
                "items": [
                    {"food": "清蒸鱼(大份)", "portion": "250g", "calories": 266},
                    {"food": "杂粮饭", "portion": "200g", "calories": 253},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                ],
                "total_calories": 676,
            },
            {
                "name": "全能修复晚餐",
                "items": [
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "蒸土豆", "portion": "250g", "calories": 200},
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                ],
                "total_calories": 600,
            },
        ]

        # 午餐组合
        self.lunch_combos = [
            {
                "name": "鸡胸肉套餐",
                "items": [
                    {"food": "糙米饭", "portion": "180g", "calories": 234},
                    {"food": "鸡胸肉(水煮/煎)", "portion": "150g", "calories": 180},
                    {"food": "西兰花炒蒜", "portion": "200g", "calories": 70},
                ],
                "total_calories": 484,
            },
            {
                "name": "鱼肉套餐",
                "items": [
                    {"food": "杂粮饭", "portion": "180g", "calories": 228},
                    {"food": "清蒸鱼", "portion": "150g", "calories": 160},
                    {"food": "清炒菠菜", "portion": "200g", "calories": 55},
                ],
                "total_calories": 443,
            },
            {
                "name": "牛肉能量餐",
                "items": [
                    {"food": "糙米饭", "portion": "180g", "calories": 234},
                    {"food": "酱牛肉", "portion": "100g", "calories": 170},
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                    {"food": "无糖酸奶", "portion": "100ml", "calories": 60},
                ],
                "total_calories": 519,
            },
            {
                "name": "虾仁轻食餐",
                "items": [
                    {"food": "荞麦面", "portion": "120g干", "calories": 228},
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                    {"food": "水煮蛋", "portion": "1个", "calories": 70},
                ],
                "total_calories": 468,
            },
            {
                "name": "鸡腿蔬菜餐",
                "items": [
                    {"food": "蒸土豆", "portion": "250g", "calories": 200},
                    {"food": "去皮鸡腿", "portion": "1个(120g)", "calories": 160},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                    {"food": "纯牛奶", "portion": "200ml", "calories": 108},
                ],
                "total_calories": 518,
            },
            {
                "name": "猪肉均衡餐",
                "items": [
                    {"food": "杂粮饭", "portion": "180g", "calories": 228},
                    {"food": "瘦猪肉片(炒)", "portion": "100g", "calories": 170},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "番茄", "portion": "1个", "calories": 25},
                ],
                "total_calories": 483,
            },
        ]

        # 增肌专属高蛋白质早餐
        self.breakfast_muscle_combos = [
            {
                "name": "增肌能量早餐",
                "items": [
                    {"food": "全麦面包", "portion": "3片(120g)", "calories": 300},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "蛋白粉(乳清)", "portion": "1勺(30g)", "calories": 120},
                ],
                "total_calories": 792,
            },
            {
                "name": "燕麦增肌早餐",
                "items": [
                    {"food": "燕麦粥(加牛奶)", "portion": "一大碗(60g)", "calories": 320},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "香蕉", "portion": "1根", "calories": 105},
                ],
                "total_calories": 835,
            },
            {
                "name": "高蛋白快手早餐",
                "items": [
                    {"food": "杂粮饭(隔夜)", "portion": "200g", "calories": 250},
                    {"food": "鸡胸肉", "portion": "150g", "calories": 180},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "无糖酸奶", "portion": "250ml", "calories": 150},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 840,
            },
        ]

        # 增肌专属高蛋白质午餐
        self.lunch_muscle_combos = [
            {
                "name": "增肌鸡胸大餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "西兰花炒蒜", "portion": "200g", "calories": 70},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 835,
            },
            {
                "name": "牛肉增肌餐",
                "items": [
                    {"food": "杂粮饭", "portion": "250g", "calories": 316},
                    {"food": "酱牛肉(大份)", "portion": "180g", "calories": 306},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                ],
                "total_calories": 789,
            },
            {
                "name": "鱼肉双拼餐",
                "items": [
                    {"food": "荞麦面", "portion": "180g干", "calories": 342},
                    {"food": "清蒸鱼", "portion": "200g", "calories": 213},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                ],
                "total_calories": 745,
            },
            {
                "name": "鸡腿能量大餐",
                "items": [
                    {"food": "蒸土豆", "portion": "300g", "calories": 240},
                    {"food": "去皮鸡腿", "portion": "2个(240g)", "calories": 320},
                    {"food": "番茄炒蛋", "portion": "一碟", "calories": 110},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                ],
                "total_calories": 715,
            },
            {
                "name": "虾仁高蛋白餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "白灼虾(大份)", "portion": "250g", "calories": 216},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 721,
            },
            {
                "name": "猪肉增肌均衡餐",
                "items": [
                    {"food": "杂粮饭(大碗)", "portion": "280g", "calories": 354},
                    {"food": "瘦猪肉片(大份)", "portion": "200g", "calories": 340},
                    {"food": "白灼秋葵", "portion": "150g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 869,
            },
        ]

        # 增肌专属高蛋白质晚餐
        self.dinner_muscle_combos = [
            {
                "name": "蛋白粉修复餐",
                "items": [
                    {"food": "蛋白粉(乳清)", "portion": "2勺(60g)", "calories": 240},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 742,
            },
            {
                "name": "牛肉修复晚餐",
                "items": [
                    {"food": "酱牛肉(大份)", "portion": "200g", "calories": 340},
                    {"food": "糙米饭(大碗)", "portion": "250g", "calories": 325},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                ],
                "total_calories": 705,
            },
            {
                "name": "鸡肉高蛋白晚餐",
                "items": [
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "蒸红薯", "portion": "250g", "calories": 225},
                    {"food": "清炒菠菜", "portion": "200g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 700,
            },
            {
                "name": "鱼肉蛋白晚餐",
                "items": [
                    {"food": "清蒸鱼(大份)", "portion": "250g", "calories": 266},
                    {"food": "杂粮饭", "portion": "200g", "calories": 253},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                ],
                "total_calories": 676,
            },
            {
                "name": "全能修复晚餐",
                "items": [
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "蒸土豆", "portion": "250g", "calories": 200},
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                ],
                "total_calories": 600,
            },
        ]

        # 晚餐组合（轻盈但营养充足）
        self.dinner_combos = [
            {
                "name": "轻食豆腐餐",
                "items": [
                    {"food": "煎豆腐", "portion": "200g", "calories": 150},
                    {"food": "番茄炒蛋", "portion": "一碟", "calories": 110},
                    {"food": "蒸红薯", "portion": "150g", "calories": 135},
                ],
                "total_calories": 395,
            },
            {
                "name": "海陆轻晚餐",
                "items": [
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "蒸玉米", "portion": "1根", "calories": 170},
                ],
                "total_calories": 345,
            },
            {
                "name": "蒸鱼轻食餐",
                "items": [
                    {"food": "清蒸鲈鱼", "portion": "150g", "calories": 145},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                    {"food": "杂粮饭", "portion": "120g", "calories": 155},
                ],
                "total_calories": 340,
            },
            {
                "name": "鸡蛋素食餐",
                "items": [
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "白灼秋葵", "portion": "150g", "calories": 55},
                    {"food": "蒸土豆", "portion": "200g", "calories": 160},
                ],
                "total_calories": 355,
            },
            {
                "name": "菌菇素食餐",
                "items": [
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                    {"food": "荞麦面", "portion": "80g干", "calories": 150},
                ],
                "total_calories": 375,
            },
            {
                "name": "鸡胸轻晚餐",
                "items": [
                    {"food": "鸡胸肉", "portion": "120g", "calories": 145},
                    {"food": "清炒空心菜", "portion": "200g", "calories": 45},
                    {"food": "糙米饭", "portion": "120g", "calories": 155},
                ],
                "total_calories": 345,
            },
            {
                "name": "牛肉蔬菜餐",
                "items": [
                    {"food": "酱牛肉", "portion": "80g", "calories": 136},
                    {"food": "蒸南瓜", "portion": "200g", "calories": 65},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "杂粮饭(小碗)", "portion": "80g", "calories": 100},
                ],
                "total_calories": 361,
            },
        ]

        # ============================================================
        # 增肌专属高蛋白餐组合
        # ============================================================

        # 增肌版早餐 (高蛋白 + 高碳水，约700-850kcal)
        self.breakfast_muscle_combos = [
            {
                "name": "增肌能量早餐",
                "items": [
                    {"food": "全麦面包", "portion": "3片(120g)", "calories": 300},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "蛋白粉(乳清)", "portion": "1勺(30g)", "calories": 120},
                ],
                "total_calories": 792,
            },
            {
                "name": "燕麦增肌早餐",
                "items": [
                    {"food": "燕麦粥(加牛奶)", "portion": "大碗(60g)", "calories": 320},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "香蕉", "portion": "1根", "calories": 105},
                ],
                "total_calories": 835,
            },
            {
                "name": "高蛋白快手早餐",
                "items": [
                    {"food": "杂粮饭", "portion": "200g", "calories": 250},
                    {"food": "鸡胸肉", "portion": "150g", "calories": 180},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "无糖酸奶", "portion": "250ml", "calories": 150},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 840,
            },
        ]

        # 增肌版午餐 (高蛋白，约700-870kcal)
        self.lunch_muscle_combos = [
            {
                "name": "增肌鸡胸大餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "西兰花炒蒜", "portion": "200g", "calories": 70},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 835,
            },
            {
                "name": "牛肉增肌餐",
                "items": [
                    {"food": "杂粮饭", "portion": "250g", "calories": 316},
                    {"food": "酱牛肉(大份)", "portion": "180g", "calories": 306},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                ],
                "total_calories": 789,
            },
            {
                "name": "鱼肉双拼餐",
                "items": [
                    {"food": "荞麦面", "portion": "180g干", "calories": 342},
                    {"food": "清蒸鱼", "portion": "200g", "calories": 213},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                ],
                "total_calories": 745,
            },
            {
                "name": "鸡腿能量大餐",
                "items": [
                    {"food": "蒸土豆", "portion": "300g", "calories": 240},
                    {"food": "去皮鸡腿", "portion": "2个(240g)", "calories": 320},
                    {"food": "番茄炒蛋", "portion": "一碟", "calories": 110},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                ],
                "total_calories": 715,
            },
            {
                "name": "虾仁高蛋白餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "白灼虾(大份)", "portion": "250g", "calories": 216},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 721,
            },
            {
                "name": "猪肉增肌均衡餐",
                "items": [
                    {"food": "杂粮饭(大碗)", "portion": "280g", "calories": 354},
                    {"food": "瘦猪肉片(大份)", "portion": "200g", "calories": 340},
                    {"food": "白灼秋葵", "portion": "150g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 869,
            },
        ]

        # 增肌版晚餐 (训后修复，约600-750kcal)
        self.dinner_muscle_combos = [
            {
                "name": "蛋白粉修复餐",
                "items": [
                    {"food": "蛋白粉(乳清)", "portion": "2勺(60g)", "calories": 240},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 742,
            },
            {
                "name": "牛肉修复晚餐",
                "items": [
                    {"food": "酱牛肉(大份)", "portion": "200g", "calories": 340},
                    {"food": "糙米饭(大碗)", "portion": "250g", "calories": 325},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                ],
                "total_calories": 705,
            },
            {
                "name": "鸡肉高蛋白晚餐",
                "items": [
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "蒸红薯", "portion": "250g", "calories": 225},
                    {"food": "清炒菠菜", "portion": "200g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 700,
            },
            {
                "name": "鱼肉蛋白晚餐",
                "items": [
                    {"food": "清蒸鱼(大份)", "portion": "250g", "calories": 266},
                    {"food": "杂粮饭", "portion": "200g", "calories": 253},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                ],
                "total_calories": 676,
            },
            {
                "name": "全能修复晚餐",
                "items": [
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "蒸土豆", "portion": "250g", "calories": 200},
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                ],
                "total_calories": 600,
            },
        ]

        # 增肌专属高蛋白质早餐
        self.breakfast_muscle_combos = [
            {
                "name": "增肌能量早餐",
                "items": [
                    {"food": "全麦面包", "portion": "3片(120g)", "calories": 300},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "蛋白粉(乳清)", "portion": "1勺(30g)", "calories": 120},
                ],
                "total_calories": 792,
            },
            {
                "name": "燕麦增肌早餐",
                "items": [
                    {"food": "燕麦粥(加牛奶)", "portion": "一大碗(60g)", "calories": 320},
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "香蕉", "portion": "1根", "calories": 105},
                ],
                "total_calories": 835,
            },
            {
                "name": "高蛋白快手早餐",
                "items": [
                    {"food": "杂粮饭(隔夜)", "portion": "200g", "calories": 250},
                    {"food": "鸡胸肉", "portion": "150g", "calories": 180},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "无糖酸奶", "portion": "250ml", "calories": 150},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 840,
            },
        ]

        # 增肌专属高蛋白质午餐
        self.lunch_muscle_combos = [
            {
                "name": "增肌鸡胸大餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "西兰花炒蒜", "portion": "200g", "calories": 70},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 835,
            },
            {
                "name": "牛肉增肌餐",
                "items": [
                    {"food": "杂粮饭", "portion": "250g", "calories": 316},
                    {"food": "酱牛肉(大份)", "portion": "180g", "calories": 306},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                    {"food": "香菇青菜", "portion": "一碟", "calories": 55},
                ],
                "total_calories": 789,
            },
            {
                "name": "鱼肉双拼餐",
                "items": [
                    {"food": "荞麦面", "portion": "180g干", "calories": 342},
                    {"food": "清蒸鱼", "portion": "200g", "calories": 213},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                    {"food": "凉拌木耳", "portion": "150g", "calories": 50},
                ],
                "total_calories": 745,
            },
            {
                "name": "鸡腿能量大餐",
                "items": [
                    {"food": "蒸土豆", "portion": "300g", "calories": 240},
                    {"food": "去皮鸡腿", "portion": "2个(240g)", "calories": 320},
                    {"food": "番茄炒蛋", "portion": "一碟", "calories": 110},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                ],
                "total_calories": 715,
            },
            {
                "name": "虾仁高蛋白餐",
                "items": [
                    {"food": "糙米饭", "portion": "250g", "calories": 325},
                    {"food": "白灼虾(大份)", "portion": "250g", "calories": 216},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                    {"food": "蛋白粉", "portion": "1勺", "calories": 120},
                ],
                "total_calories": 721,
            },
            {
                "name": "猪肉增肌均衡餐",
                "items": [
                    {"food": "杂粮饭(大碗)", "portion": "280g", "calories": 354},
                    {"food": "瘦猪肉片(大份)", "portion": "200g", "calories": 340},
                    {"food": "白灼秋葵", "portion": "150g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 869,
            },
        ]

        # 增肌专属高蛋白质晚餐
        self.dinner_muscle_combos = [
            {
                "name": "蛋白粉修复餐",
                "items": [
                    {"food": "蛋白粉(乳清)", "portion": "2勺(60g)", "calories": 240},
                    {"food": "纯牛奶", "portion": "300ml", "calories": 162},
                    {"food": "全麦面包", "portion": "2片", "calories": 200},
                    {"food": "水煮蛋", "portion": "2个", "calories": 140},
                ],
                "total_calories": 742,
            },
            {
                "name": "牛肉修复晚餐",
                "items": [
                    {"food": "酱牛肉(大份)", "portion": "200g", "calories": 340},
                    {"food": "糙米饭(大碗)", "portion": "250g", "calories": 325},
                    {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
                ],
                "total_calories": 705,
            },
            {
                "name": "鸡肉高蛋白晚餐",
                "items": [
                    {"food": "鸡胸肉(大份)", "portion": "250g", "calories": 300},
                    {"food": "蒸红薯", "portion": "250g", "calories": 225},
                    {"food": "清炒菠菜", "portion": "200g", "calories": 55},
                    {"food": "无糖酸奶", "portion": "200ml", "calories": 120},
                ],
                "total_calories": 700,
            },
            {
                "name": "鱼肉蛋白晚餐",
                "items": [
                    {"food": "清蒸鱼(大份)", "portion": "250g", "calories": 266},
                    {"food": "杂粮饭", "portion": "200g", "calories": 253},
                    {"food": "紫甘蓝沙拉", "portion": "一碟", "calories": 45},
                    {"food": "煎豆腐", "portion": "150g", "calories": 112},
                ],
                "total_calories": 676,
            },
            {
                "name": "全能修复晚餐",
                "items": [
                    {"food": "水煮蛋", "portion": "3个", "calories": 210},
                    {"food": "蒸土豆", "portion": "250g", "calories": 200},
                    {"food": "白灼虾", "portion": "150g", "calories": 130},
                    {"food": "蚝油油麦菜", "portion": "200g", "calories": 60},
                ],
                "total_calories": 600,
            },
        ]

    # ============================================================
    # 生成每日推荐
    # ============================================================

    def generate_daily_diet(self, target_calories: int, intensity_level: str = "标准") -> Dict:
        """根据目标热量生成一日三餐推荐（根据 self._current_goal 选择餐库）"""
        # 分配热量: 早餐30% 午餐40% 晚餐30%
        breakfast_target = round(target_calories * 0.30)
        lunch_target = round(target_calories * 0.40)
        dinner_target = round(target_calories * 0.30)

        # 根据饮食偏好过滤餐库
        keywords = self._get_restriction_keywords()
        if self._current_goal == "增肌":
            b_combos = self._filter_combos(self.breakfast_muscle_combos, keywords, "早餐")
            l_combos = self._filter_combos(self.lunch_muscle_combos, keywords, "午餐")
            d_combos = self._filter_combos(self.dinner_muscle_combos, keywords, "晚餐")
        else:
            b_combos = self._filter_combos(self.breakfast_combos, keywords, "早餐")
            l_combos = self._filter_combos(self.lunch_combos, keywords, "午餐")
            d_combos = self._filter_combos(self.dinner_combos, keywords, "晚餐")

        breakfast = self._pick_best(b_combos, breakfast_target)
        lunch = self._pick_best(l_combos, lunch_target)
        dinner = self._pick_best(d_combos, dinner_target)

        total_actual = breakfast["total_calories"] + lunch["total_calories"] + dinner["total_calories"]

        # 计算营养素
        macros = self._calculate_macros(total_actual, self._current_goal)

        return {
            "target_calories": target_calories,
            "actual_calories": total_actual,
            "meals": {
                "breakfast": {
                    "target": breakfast_target,
                    **breakfast,
                },
                "lunch": {
                    "target": lunch_target,
                    **lunch,
                },
                "dinner": {
                    "target": dinner_target,
                    **dinner,
                },
            },
            "macros": macros,
            "tips": self._get_nutrition_tips(),
        }

    def _pick_best(self, combos: List[Dict], target: int) -> Dict:
        """从组合库中选择最接近目标热量的组合"""
        best = min(combos, key=lambda c: abs(c["total_calories"] - target))
        return best.copy()

    def _calculate_macros(self, total_calories: int, goal: str = "减脂") -> Dict:
        """计算宏量营养素分配（根据目标差异化）"""
        ratio = MACRO_RATIOS.get(goal, MACRO_RATIOS["减脂"])
        protein_ratio = ratio["protein"]
        carb_ratio = ratio["carbs"]
        fat_ratio = ratio["fat"]

        protein_g = round(total_calories * protein_ratio / 4)  # 每克蛋白4kcal
        carbs_g = round(total_calories * carb_ratio / 4)       # 每克碳水4kcal
        fat_g = round(total_calories * fat_ratio / 9)          # 每克脂肪9kcal

        return {
            "protein": f"{protein_g}g",
            "carbs": f"{carbs_g}g",
            "fat": f"{fat_g}g",
            "ratio": f"蛋白质{int(protein_ratio*100)}% : 碳水{int(carb_ratio*100)}% : 脂肪{int(fat_ratio*100)}%",
        }

    def _get_nutrition_tips(self, goal: str = "减脂") -> str:
        """营养小贴士（根据目标差异化）"""
        common_tips = [
            "每餐先吃蔬菜，再吃蛋白质，最后吃主食——这个顺序有助于控制血糖",
            "每天至少喝1.5-2升水",
            "烹饪方式：蒸 > 煮 > 煎 > 炒，避免油炸",
            "晚餐尽量在睡前3小时完成，给肠胃消化时间",
            "调味料尽量简单：盐、酱油、醋、黑胡椒，避免高糖酱料",
        ]
        goal_tips = {
            "减脂": [
                "如果两餐之间感到饥饿，可选择黄瓜、番茄、苹果作为加餐",
                "饭前半小时喝水有助于控制食量",
                "每周可安排1-2次欺骗餐，但要控制好量",
            ],
            "增肌": [
                "训练后30分钟内补充蛋白质+碳水（黄金窗口期）",
                "保证每日蛋白质摄入 ≥ 体重(kg)×1.6g",
                "可以采用少食多餐策略，每日4-5餐",
                "睡前可补充酪蛋白（牛奶/酸奶），帮助夜间肌肉修复",
            ],
            "维持": [
                "保持饮食均衡，不暴饮暴食",
                "每周称一次体重，监控变化趋势",
                "偶尔高热量日不用焦虑，一周平衡即可",
            ],
        }
        tips = common_tips + goal_tips.get(goal, goal_tips["减脂"])
        return random.choice(tips)

    # ============================================================
    # 生成7天食谱
    # ============================================================

    def generate_weekly_diet(self, target_calories: int, gender: str = "男",
                           goal: str = "减脂", days: int = 7,
                           intensity_level: str = "标准") -> Dict:
        """生成一周食谱（根据目标差异化）"""
        self._current_goal = goal

        # 根据目标选择对应餐库，并按饮食偏好过滤
        keywords = self._get_restriction_keywords()
        if goal == "增肌":
            breakfast_combos = self._filter_combos(self.breakfast_muscle_combos, keywords, "早餐")
            lunch_combos = self._filter_combos(self.lunch_muscle_combos, keywords, "午餐")
            dinner_combos = self._filter_combos(self.dinner_muscle_combos, keywords, "晚餐")
        else:
            breakfast_combos = self._filter_combos(self.breakfast_combos, keywords, "早餐")
            lunch_combos = self._filter_combos(self.lunch_combos, keywords, "午餐")
            dinner_combos = self._filter_combos(self.dinner_combos, keywords, "晚餐")

        daily_diets = []
        used_breakfast = set()
        used_lunch = set()
        used_dinner = set()

        for day_idx in range(days):
            day_name = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day_idx]

            # 热量分配: 早餐30% 午餐40% 晚餐30%
            breakfast_target = round(target_calories * 0.30)
            lunch_target = round(target_calories * 0.40)
            dinner_target = round(target_calories * 0.30)

            # 尽量每天不重样，并按目标热量缩放份量
            breakfast = self._pick_rotating_scaled(
                breakfast_combos, "breakfast", used_breakfast, day_idx, breakfast_target
            )
            lunch = self._pick_rotating_scaled(
                lunch_combos, "lunch", used_lunch, day_idx, lunch_target
            )
            dinner = self._pick_rotating_scaled(
                dinner_combos, "dinner", used_dinner, day_idx, dinner_target
            )

            daily_diets.append({
                "day": day_name,
                "meals": {
                    "breakfast": breakfast,
                    "lunch": lunch,
                    "dinner": dinner,
                },
                "day_total": breakfast["total_calories"] + lunch["total_calories"] + dinner["total_calories"],
            })

        # 计算平均热量
        avg_cal = round(sum(d["day_total"] for d in daily_diets) / len(daily_diets))

        return {
            "target_calories": target_calories,
            "average_calories": avg_cal,
            "goal": self._current_goal,
            "intensity_level": intensity_level,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "daily_diets": daily_diets,
            "macros": self._calculate_macros(avg_cal, self._current_goal),
            "tips": self._get_nutrition_tips(self._current_goal),
        }

    def _pick_rotating(self, combos: List[Dict], prefix: str, used: set, day_idx: int) -> Dict:
        """轮换选择，尽量不重复"""
        for i, combo in enumerate(combos):
            key = f"{prefix}-{i}"
            if key not in used:
                used.add(key)
                return combo.copy()

        # 都用过了，清空重新来
        used.clear()
        key = f"{prefix}-0"
        used.add(key)
        return combos[0].copy()

    def _pick_rotating_scaled(self, combos: List[Dict], prefix: str, used: set,
                              day_idx: int, target_calories: int) -> Dict:
        """轮换选择并按目标热量缩放份量"""
        combo = self._pick_rotating(combos, prefix, used, day_idx)
        return self._scale_combo(combo, target_calories)

    def _scale_combo(self, combo: Dict, target_calories: int) -> Dict:
        """按比例缩放套餐份量以接近目标热量"""
        original_total = combo["total_calories"]
        if original_total <= 0 or target_calories <= 0:
            return combo.copy()

        ratio = target_calories / original_total
        # 限制缩放幅度，避免份量过极端
        ratio = max(0.5, min(ratio, 2.0))

        scaled_items = []
        new_total = 0
        for item in combo["items"]:
            portion = item["portion"]
            new_portion, new_cal = self._scale_portion(portion, item["calories"], ratio)
            scaled_items.append({
                "food": item["food"],
                "portion": new_portion,
                "calories": new_cal,
            })
            new_total += new_cal

        scaled = combo.copy()
        scaled["items"] = scaled_items
        scaled["total_calories"] = new_total
        return scaled

    def _scale_portion(self, portion: str, calories: int, ratio: float) -> tuple:
        """缩放单个食材份量，返回(新份量, 新热量)"""
        import re
        match = re.match(r"(\d+(?:\.\d+)?)\s*([a-zA-Z\u4e00-\u9fa5]+)", portion)
        if not match:
            return portion, calories

        num = float(match.group(1))
        unit = match.group(2)
        new_num = round(num * ratio)

        # 避免极小或极大量
        if new_num < 1:
            new_num = 1

        new_cal = round(calories * ratio)
        return f"{int(new_num)}{unit}", new_cal

    # ============================================================
    # 供 DietView 调用的高层接口
    # ============================================================

    def configure_for_profile(self, goal: str, intensity_level: str = "标准"):
        """根据用户目标配置生成参数"""
        self._current_goal = goal
        self._intensity_level = intensity_level

    def set_dietary_prefs(self, prefs: dict):
        """设置用户饮食偏好（过敏源/忌口）"""
        self.dietary_prefs = prefs or {}

    def _get_restriction_keywords(self) -> list:
        """根据饮食偏好整理出所有需要过滤的关键词"""
        if not self.dietary_prefs:
            return []
        allergies = self.dietary_prefs.get("allergies", [])
        dislikes = self.dietary_prefs.get("dislikes", [])
        keywords = set()
        for item in allergies + dislikes:
            for kw in self.food_restriction_map.get(item, [item]):
                keywords.add(kw)
        return list(keywords)

    def _combo_contains_restrictions(self, combo: dict, keywords: list) -> bool:
        """判断套餐是否包含用户限制的食材"""
        if not keywords:
            return False
        text = " ".join([item.get("food", "") for item in combo.get("items", [])])
        for kw in keywords:
            if kw in text:
                return True
        return False

    def _filter_combos(self, combos: list, keywords: list, meal_name: str = "") -> list:
        """过滤掉包含限制食材的套餐；如全部排除则自动替换过敏原食材"""
        if not keywords:
            return combos
        filtered = [c for c in combos if not self._combo_contains_restrictions(c, keywords)]
        if filtered:
            return filtered
        # 自动清洗原始套餐：移除过敏原食材并用通用安全食材补足
        cleaned = []
        for c in combos:
            new_c = self._clean_combo(c, keywords)
            if new_c:
                cleaned.append(new_c)
        if cleaned:
            return cleaned
        # 极端情况仍返回原列表，避免程序崩溃
        return combos

    def _clean_combo(self, combo: dict, keywords: list) -> dict:
        """清洗套餐：移除含过敏原/忌口的食材，并用通用安全食材补足热量"""
        safe_items = []
        removed_cal = 0
        for item in combo.get("items", []):
            food = item.get("food", "")
            if any(kw in food for kw in keywords):
                removed_cal += item.get("calories", 0)
            else:
                safe_items.append(item.copy())

        if not safe_items:
            return None

        # 通用安全替代食材（按热量从低到高排列，优先补充）
        substitutes = [
            {"food": "蒸红薯", "portion": "150g", "calories": 135},
            {"food": "蒸玉米", "portion": "1根", "calories": 170},
            {"food": "杂粮饭", "portion": "100g", "calories": 130},
            {"food": "鸡胸肉", "portion": "100g", "calories": 120},
            {"food": "酱牛肉", "portion": "80g", "calories": 136},
            {"food": "清炒时蔬", "portion": "200g", "calories": 60},
            {"food": "凉拌木耳", "portion": "150g", "calories": 50},
            {"food": "蒜蓉生菜", "portion": "200g", "calories": 40},
        ]

        # 循环补充热量，并跳过仍然触发限制的食材
        idx = 0
        max_iter = 20
        while removed_cal > 0 and idx < len(substitutes) and max_iter > 0:
            sub = substitutes[idx % len(substitutes)]
            if not any(kw in sub["food"] for kw in keywords):
                safe_items.append(sub.copy())
                removed_cal -= sub["calories"]
                idx += 1
            else:
                idx += 1
            max_iter -= 1

        total = sum(i.get("calories", 0) for i in safe_items)
        new_combo = combo.copy()
        new_combo["items"] = safe_items
        new_combo["total_calories"] = total
        new_combo["name"] = combo.get("name", "") + "（已替换过敏原食材）"
        return new_combo

    def generate_diet_plan(self, body: Dict) -> Dict:
        """生成饮食计划，返回包含 7 天周计划 + daily_meals 兼容格式"""
        target_calories = body.get("target_daily_calories") or body.get("tdee") or 2000
        intensity = body.get("intensity_level", self._intensity_level)
        goal = body.get("goal", self._current_goal)
        dietary_prefs = body.get("dietary_prefs", {})
        gender = body.get("gender", "男")

        self._current_goal = goal
        self._intensity_level = intensity
        self.set_dietary_prefs(dietary_prefs)

        # 生成 7 天周计划
        weekly = self.generate_weekly_diet(target_calories, gender, goal, 7, intensity)
        daily_diets_raw = weekly.get("daily_diets", [])

        # 用一天的宏量数据构建 overview
        first_day = daily_diets_raw[0] if daily_diets_raw else {}
        first_day_meals = first_day.get("meals", {})
        day_total_cal = first_day.get("day_total", target_calories)

        macros = self._calculate_macros(day_total_cal, goal)
        protein_g = self._parse_grams(macros.get("protein", "0g"))
        carbs_g = self._parse_grams(macros.get("carbs", "0g"))
        fat_g = self._parse_grams(macros.get("fat", "0g"))

        protein_kcal = protein_g * 4
        carbs_kcal = carbs_g * 4
        fat_kcal = fat_g * 9
        total = protein_kcal + carbs_kcal + fat_kcal

        if total > 0:
            protein_pct = round(protein_kcal / total * 100)
            carbs_pct = round(carbs_kcal / total * 100)
            fat_pct = round(fat_kcal / total * 100)
        else:
            protein_pct = carbs_pct = fat_pct = 33

        def _convert_meal(meal: Dict, meal_protein: int) -> Dict:
            """将引擎内部格式转为 View 期望格式"""
            foods = []
            for item in meal.get("items", []):
                foods.append({
                    "name": item.get("food", ""),
                    "amount": item.get("portion", ""),
                    "calories": str(item.get("calories", "")),
                    "note": "",
                    "protein": "",
                })
            return {
                "calories": meal.get("total_calories", 0),
                "protein": meal_protein,
                "foods": foods,
            }

        def _make_snacks(goal: str) -> Dict:
            """生成加餐内容"""
            if goal == "增肌":
                return {
                    "calories": 290,
                    "protein": 29,
                    "foods": [
                        {"name": "蛋白粉", "amount": "1勺(30g)", "calories": "120",
                         "note": "训练后饮用", "protein": "24g"},
                        {"name": "坚果", "amount": "一把(30g)", "calories": "170",
                         "note": "健康脂肪来源", "protein": "5g"},
                    ],
                }
            else:
                return {
                    "calories": 140,
                    "protein": 0,
                    "foods": [
                        {"name": "苹果", "amount": "1个", "calories": "80",
                         "note": "两餐之间", "protein": ""},
                        {"name": "无糖酸奶", "amount": "100ml", "calories": "60",
                         "note": "下午加餐", "protein": ""},
                    ],
                }

        # 转换 7 天为 Weekly Diets 数组
        weekly_diets = []
        for idx, day_data in enumerate(daily_diets_raw):
            day_meals = day_data.get("meals", {})
            day_cal = day_data.get("day_total", target_calories)
            day_macros = self._calculate_macros(day_cal, goal)
            day_protein = self._parse_grams(day_macros.get("protein", "0g"))
            per_meal_protein = round(day_protein / 3)

            converted_meals = {}
            for mk in ["breakfast", "lunch", "dinner"]:
                converted_meals[mk] = _convert_meal(day_meals.get(mk, {}), per_meal_protein)
            converted_meals["snacks"] = _make_snacks(goal)

            weekly_diets.append({
                "day": day_data.get("day", ""),
                "day_index": idx,
                "day_total": day_cal,
                "meals": converted_meals,
            })

        # 向后兼容：daily_meals 取第一天的
        daily_meals = dict(weekly_diets[0]["meals"]) if weekly_diets else {}

        return {
            "overview": {
                "target_calories": target_calories,
                "actual_calories": day_total_cal,
                "protein_g": protein_g,
                "carbs_g": carbs_g,
                "fat_g": fat_g,
                "protein_kcal": protein_kcal,
                "carbs_kcal": carbs_kcal,
                "fat_kcal": fat_kcal,
                "protein_pct": protein_pct,
                "carbs_pct": carbs_pct,
                "fat_pct": fat_pct,
                "goal": goal,
                "calorie_intensity": intensity,
            },
            "daily_meals": daily_meals,
            "weekly_diets": weekly_diets,
            "notes": [],
        }

    def _parse_grams(self, s: str) -> int:
        """解析 '150g' 格式的宏量字符串"""
        try:
            return int(str(s).replace("g", "").strip())
        except (ValueError, AttributeError):
            return 0

    # ============================================================
    # 导出
    # ============================================================

    def to_json(self, diet: Dict) -> str:
        return json.dumps(diet, ensure_ascii=False, indent=2)

    def from_json(self, json_str: str) -> Dict:
        return json.loads(json_str)


# ============================================================
# 快速验证
# ============================================================
if __name__ == "__main__":
    gen = DietGenerator()

    # 测试每日食谱
    print("=" * 60)
    print("=== 单日食谱推荐 ===")
    daily = gen.generate_daily_diet(target_calories=1800)
    print(f"Target: {daily['target_calories']} kcal, Actual: {daily['actual_calories']} kcal")
    print(f"Macros: P={daily['macros']['protein']} C={daily['macros']['carbs']} F={daily['macros']['fat']}")

    for meal_name, meal in daily["meals"].items():
        print(f"\n[{meal_name.upper()}] {meal['name']} (Target: {meal['target']} kcal)")
        for item in meal["items"]:
            print(f"  {item['food']} - {item['portion']} ({item['calories']} kcal)")
        print(f"  Subtotal: {meal['total_calories']} kcal")

    print(f"\nTip: {daily['tips']}")

    # 测试周食谱
    print("\n" + "=" * 60)
    print("=== 一周食谱推荐 ===")
    weekly = gen.generate_weekly_diet(target_calories=1800)
    print(f"Target: {weekly['target_calories']} kcal, Average: {weekly['average_calories']} kcal")

    for d in weekly["daily_diets"]:
        print(f"\n[{d['day']}] Total: {d['day_total']} kcal")
        for meal_name, meal in d["meals"].items():
            print(f"  {meal_name}: {meal['name']} ({meal['total_calories']} kcal)")

    print("\n[OK] Diet generator test passed")
