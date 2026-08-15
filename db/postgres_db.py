"""
PostgreSQL 数据库适配器
实现与 database.Database 完全相同的接口，支持数据持久化到 PostgreSQL。
当 config.DB_TYPE = "postgresql" 时自动使用此适配器。
"""

import hashlib
import json
from datetime import datetime
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import PG_HOST, PG_PORT, PG_USER, PG_PASSWORD, PG_DBNAME
from db.database import ALLOWED_VIDEO_HOSTS, is_allowed_video_url

PASSWORD_SALT = "fitness_plan_gen_2024"


def hash_password(password: str) -> str:
    """对密码进行 SHA-256 + salt 哈希"""
    salted = password + PASSWORD_SALT
    return hashlib.sha256(salted.encode("utf-8")).hexdigest()


class PostgresDatabase:
    """PostgreSQL 数据库管理类，接口与 SQLite Database 完全一致"""

    def __init__(self,
                 host: str = PG_HOST,
                 port: int = PG_PORT,
                 user: str = PG_USER,
                 password: str = PG_PASSWORD,
                 dbname: str = PG_DBNAME):
        try:
            import psycopg2
            import psycopg2.extras
        except ImportError:
            raise ImportError(
                "缺少 psycopg2 包。请运行: pip install psycopg2-binary"
            )

        self.conn = psycopg2.connect(
            host=host, port=port, user=user,
            password=password, dbname=dbname
        )
        # 开 autocommit：本应用用单条语句为主，避免某条 SQL 出错后
        # 事务处于中止态导致后续所有查询报 InFailedSqlTransaction。
        self.conn.autocommit = True
        self._create_tables()
        self._seed_exercises()

    # ============================================================
    # 建表
    # ============================================================

    def _create_tables(self):
        cursor = self.conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id          SERIAL PRIMARY KEY,
                username    VARCHAR(50) NOT NULL UNIQUE,
                password    VARCHAR(128) NOT NULL,
                created_at  TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS body_info (
                id              SERIAL PRIMARY KEY,
                user_id         INTEGER NOT NULL UNIQUE REFERENCES users(id),
                height          DOUBLE PRECISION,
                weight          DOUBLE PRECISION,
                age             INTEGER,
                gender          VARCHAR(10) DEFAULT '男',
                deficit_level   VARCHAR(10) DEFAULT '标准',
                goal            VARCHAR(10) DEFAULT '减脂',
                intensity_level VARCHAR(10) DEFAULT '标准',
                occupation      VARCHAR(100),
                activity_level  VARCHAR(50),
                dietary_prefs   TEXT,
                onboarding_completed INTEGER DEFAULT 0,
                updated_at      TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                plan_data   TEXT    NOT NULL,
                created_at  TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS diets (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                diet_data   TEXT    NOT NULL,
                created_at  TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS diet_log (
                id              SERIAL PRIMARY KEY,
                user_id         INTEGER NOT NULL REFERENCES users(id),
                diet_plan_id    INTEGER,
                date_str        VARCHAR(10) NOT NULL,
                meal_key        VARCHAR(20) NOT NULL,
                completed       SMALLINT DEFAULT 0,
                created_at      TIMESTAMP NOT NULL DEFAULT NOW(),
                UNIQUE(user_id, date_str, meal_key)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calorie_log (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                date_str    VARCHAR(10) NOT NULL,
                calories    DOUBLE PRECISION NOT NULL DEFAULT 0,
                source      VARCHAR(20) DEFAULT 'diet',
                created_at  TIMESTAMP NOT NULL DEFAULT NOW(),
                UNIQUE(user_id, date_str)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS exercises (
                id              SERIAL PRIMARY KEY,
                name            VARCHAR(100) NOT NULL,
                target_muscle   VARCHAR(100) NOT NULL,
                description     TEXT NOT NULL,
                steps           TEXT NOT NULL,
                safety_tips     TEXT NOT NULL,
                category        VARCHAR(50) NOT NULL,
                video_url       VARCHAR(500) NOT NULL DEFAULT '',
                is_builtin      INTEGER NOT NULL DEFAULT 0,
                user_id         INTEGER REFERENCES users(id),
                created_at      TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key   VARCHAR(100) PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        # 兼容旧表：添加视频链接字段
        try:
            cursor.execute("ALTER TABLE exercises ADD COLUMN IF NOT EXISTS video_url VARCHAR(500) NOT NULL DEFAULT ''")
        except Exception:
            self.conn.rollback()

        self.conn.commit()

    # ============================================================
    # 内置动作数据初始化
    # ============================================================

    def _seed_exercises(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM exercises WHERE is_builtin = 1")
        count = cursor.fetchone()[0]
        if count > 0:
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        exercises = [
            ("深蹲", "股四头肌、臀大肌",
             "深蹲是健身的基石动作，能全面锻炼下肢力量与核心稳定性。",
             "1. 双脚与肩同宽，脚尖微朝外\n2. 挺胸收腹，核心收紧\n3. 像坐椅子一样下蹲，膝盖方向与脚尖一致\n4. 大腿与地面平行后，发力站起\n5. 全程保持背部挺直",
             "膝盖不要超过脚尖过多；下背不要弓起；重量过大时使用深蹲架保护。",
             "力量"),
            ("硬拉", "竖脊肌、臀大肌、腘绳肌",
             "硬拉是发展后链力量的王牌动作，能强化整个背部、臀部和腿部。",
             "1. 双脚与髋同宽，杠铃在脚掌正上方\n2. 屈髋屈膝握住杠铃，背部挺直\n3. 核心收紧，挺胸，肩胛骨后收\n4. 同时伸髋伸膝，将杠铃沿小腿拉起\n5. 站直后稍作停顿，控制下放",
             "全程保持下背挺直，不要弓腰；初学先用轻重量感受发力；拉起时不要过度后仰。",
             "力量"),
            ("卧推", "胸大肌、三角肌前束、肱三头肌",
             "卧推是发展上肢推力的经典动作，主要锻炼胸部肌肉。",
             "1. 仰卧在平板凳上，双脚踩实地面\n2. 握住杠铃，手距略宽于肩\n3. 将杠铃从架上取下，置于胸口正上方\n4. 缓慢下放至胸口轻触，肘部与身体约呈45°\n5. 发力将杠铃推回起始位置",
             "务必使用保护架或有伙伴保护；不要反弹杠铃；手腕保持中立位。",
             "力量"),
            ("引体向上", "背阔肌、肱二头肌",
             "引体向上是衡量上肢拉力水平的黄金标准动作。",
             "1. 双手正握单杠，手距略宽于肩\n2. 核心收紧，身体保持稳定（不晃动）\n3. 背部发力，将身体向上拉起\n4. 下巴超过单杠后，控制下放\n5. 最低点时手臂不完全放松",
             "不要借力晃身（Kipping除外）；下落时控制速度不要猛降；肩关节有问题者谨慎进行。",
             "力量"),
            ("俯卧撑", "胸大肌、三角肌前束、肱三头肌",
             "俯卧撑是最基础的自重推力训练，随时随地可做。",
             "1. 双手略宽于肩，身体呈一条直线\n2. 核心收紧，臀部不下垂不翘起\n3. 屈肘缓慢下降，胸口接近地面\n4. 肘部与身体约呈45°，不要外展\n5. 发力推回起始位置",
             "腰部不要塌陷；手腕不舒服可改用拳握或俯卧撑架；膝盖着地降低难度。",
             "力量"),
            ("哑铃弯举", "肱二头肌",
             "哑铃弯举是最经典的手臂训练动作，塑造肱二头肌线条。",
             "1. 自然站立，双手各持哑铃于体侧\n2. 大臂固定不动，仅前臂弯举\n3. 将哑铃弯举至肩前，顶峰收缩1秒\n4. 缓慢下放，控制离心阶段\n5. 交替或同时进行均可",
             "不要借力晃身；大臂保持固定；选择合适重量，避免代偿。",
             "力量"),
            ("哑铃推举", "三角肌、肱三头肌",
             "哑铃推举是锻炼肩膀的王牌动作，打造立体肩部线条。",
             "1. 坐于凳上，靠背支撑，双手持哑铃于肩侧\n2. 掌心朝前，核心收紧\n3. 将哑铃向上推起，直到手臂接近伸直\n4. 顶端稍停，控制下放\n5. 全程感受肩部发力",
             "不要拱腰借力；下放时不要过低超过肩膀高度；肩关节有伤用轻重量。",
             "力量"),
            ("平板支撑", "核心肌群",
             "平板支撑是锻炼核心稳定性的顶级自重动作。",
             "1. 俯卧，用前臂和脚尖支撑身体\n2. 肘部在肩膀正下方\n3. 身体从头到脚保持一条直线\n4. 核心收紧，保持正常呼吸\n5. 坚持30-60秒，逐渐增加时长",
             "腰部不要塌陷或拱起；不要憋气；感觉腰疼立即停止。",
             "力量"),
            ("臀桥", "臀大肌、腘绳肌",
             "臀桥是激活臀部、改善臀型的核心动作。",
             "1. 仰卧，双膝弯曲，双脚平踩地面\n2. 手臂放在身体两侧，掌心朝下\n3. 收紧臀部，将髋部向上推起\n4. 身体从肩到膝呈一条直线\n5. 顶峰收缩2秒，缓慢下放",
             "不要过度伸展下背；发力点集中在臀部而非腰部；可单腿进阶增加难度。",
             "力量"),
            ("卷腹", "腹直肌",
             "卷腹是锻炼腹部最安全的动作之一，比仰卧起坐更保护腰椎。",
             "1. 仰卧，双膝弯曲，双脚平踩地面\n2. 双手轻放耳侧或交叉于胸前\n3. 呼气，上背部离地卷起\n4. 感受腹肌收缩，下背部始终贴地\n5. 吸气缓慢回到起始位置",
             "不要用手猛拉头部；下背部保持贴地；颈部放松不要过度前伸。",
             "力量"),
            ("保加利亚分腿蹲", "股四头肌、臀大肌",
             "保加利亚分腿蹲能有效纠正左右腿力量不平衡，强化稳定肌群。",
             "1. 后脚搭在凳子边缘，前脚向前跨一步\n2. 保持上半身直立，核心收紧\n3. 屈前膝缓慢下蹲，后膝接近地面\n4. 前脚后跟发力推回起始位置\n5. 完成一侧后换腿",
             "前膝不要过度超过脚尖；保持平衡可手扶墙壁辅助；选择平坦稳固的凳子。",
             "力量"),
            ("哑铃划船", "背阔肌、菱形肌",
             "哑铃划船能有效加厚背部，改善圆肩驼背体态。",
             "1. 左手持哑铃，右手撑凳，左膝跪凳\n2. 背部挺直与地面接近平行\n3. 哑铃从最低点向腰部方向拉起\n4. 感受背部挤压，顶峰收缩1秒\n5. 缓慢下放至手臂伸直",
             "保持背部挺直不要弓腰；拉动时不要过度旋转躯干；先轻重量学会背部发力感。",
             "力量"),
            ("三头臂屈伸", "肱三头肌",
             "臂屈伸是锻炼手臂后侧的最佳动作之一，消除拜拜肉。",
             "1. 坐于凳边，双手撑凳缘，手指朝前\n2. 臀部离开凳子，身体悬空\n3. 屈肘缓慢下降，手臂约呈90°\n4. 肱三头肌发力将身体推回\n5. 全程保持背部贴近凳子",
             "不要下降过深以免肩关节压力过大；手指朝前减少手腕压力；进阶可垫高双脚。",
             "力量"),
            ("开合跳", "全身有氧",
             "开合跳是高效的热身动作，能快速提升心率进入运动状态。",
             "1. 双脚并拢站立，双臂自然放于体侧\n2. 跳起，双脚打开略宽于肩，双手在头顶击掌\n3. 再次跳起，恢复起始姿势\n4. 保持节奏，持续30-60秒\n5. 落地时膝盖微屈缓冲",
             "穿缓冲好的鞋子进行；落地轻一些保护膝盖；膝关节不适者改为低冲击版。",
             "有氧"),
            ("波比跳", "全身有氧",
             "波比跳是最全面的燃脂动作，集深蹲、俯卧撑、跳跃于一体。",
             "1. 站立，下蹲双手撑地\n2. 双脚向后跳至俯卧撑姿势\n3. 做一个俯卧撑（可选）\n4. 双脚跳回手旁\n5. 垂直向上跳起，手臂上举",
             "初学者可省略俯卧撑和跳跃；注意落地缓冲；心率过高时及时休息。",
             "有氧"),
            ("高抬腿", "全身有氧",
             "高抬腿是提升心率和腿部爆发力的高效动作。",
             "1. 自然站立，核心收紧\n2. 原地快速交替抬膝，大腿尽量与地面平行\n3. 配合摆臂，保持节奏\n4. 每次持续30-45秒",
             "保持上半身稳定不要过度后仰；落地轻一些；场地要平坦无障碍。",
             "有氧"),
            ("登山跑", "核心、有氧",
             "登山跑同时锻炼核心稳定性和心肺功能。",
             "1. 俯卧撑起始姿势，手腕在肩下方\n2. 核心收紧，身体呈直线\n3. 交替将膝盖向胸口方向快速提拉\n4. 保持节奏，持续30-45秒",
             "臀部不要翘起或下沉；保持核心全程收紧；手腕不舒服可用拳握方式。",
             "有氧"),
            ("弓步行走", "股四头肌、臀大肌",
             "弓步行走是功能性训练动作，提升腿部力量和平衡能力。",
             "1. 自然站立，双手叉腰或持哑铃\n2. 向前跨一大步，后膝降至接近地面\n3. 双膝均呈约90°\n4. 前脚发力，后脚向前迈出下一步\n5. 像走路一样交替向前",
             "前膝不要超过脚尖过多；保持上半身直立；步幅不宜过大以免失去平衡。",
             "力量"),
            ("侧平举", "三角肌中束",
             "侧平举是打造宽阔肩膀的必备动作，增加肩部宽度。",
             "1. 双脚与肩同宽，双手持轻重量哑铃于体侧\n2. 微屈肘，核心收紧\n3. 将哑铃从体侧向上平举至与肩同高\n4. 顶峰稍停，控制下放\n5. 不要借力晃动身体",
             "使用轻重量，注重肌肉感受；不要耸肩上提（避免斜方肌代偿）；动作速度慢而稳。",
             "力量"),
            ("拉伸-腿后侧", "腘绳肌",
             "训练后拉伸腘绳肌，有助于恢复和增加柔韧性。",
             "1. 坐在地上，一腿伸直一腿弯曲\n2. 身体前倾，双手伸向伸直腿的脚尖\n3. 感受到腿后侧牵拉感\n4. 保持15-30秒，自然呼吸\n5. 换腿重复",
             "不要弹震式拉伸；感到牵拉即可不要剧痛；保持呼吸不要憋气。",
             "柔韧"),
            ("拉伸-胸部", "胸大肌",
             "训练后拉伸胸肌，改善圆肩体态。",
             "1. 站立，双手在背后交握\n2. 手臂伸直，缓慢向上抬起\n3. 感受胸部前侧的拉伸感\n4. 保持15-30秒，自然呼吸",
             "不要过度用力导致肩膀不适；保持身体直立不前倾。",
             "柔韧"),
            ("拉伸-背部", "背阔肌、竖脊肌",
             "训练后放松背部肌群，缓解训练后的紧张感。",
             "1. 双手扶墙或固定物，与肩同高\n2. 向后迈步，身体前倾\n3. 背部挺直，感受背部和侧腰拉伸\n4. 保持15-30秒，自然呼吸",
             "保持下背不弓起；拉伸力度适中；配合呼吸加深拉伸效果。",
             "柔韧"),
            ("拉伸-大腿前侧", "股四头肌",
             "训练后拉伸大腿前侧，预防肌肉紧张。",
             "1. 站立，一手扶墙保持平衡\n2. 另一手握住同侧脚踝\n3. 将脚跟拉向臀部\n4. 双膝并拢，感受大腿前侧拉伸\n5. 保持15-30秒，换腿",
             "不要强行拉拽；膝盖不适者谨慎；身体保持直立不前倾。",
             "柔韧"),
            ("跳绳", "全身有氧",
             "跳绳是燃脂效率最高的有氧运动之一，方便快捷。",
             "1. 握住跳绳手柄，绳子置于身后\n2. 手腕发力摇绳，不要大幅度挥臂\n3. 双脚并拢，用前脚掌轻盈落地\n4. 膝盖微屈缓冲，不要跳太高\n5. 保持节奏，持续3-5分钟为一组",
             "穿缓冲好的鞋在平坦地面进行；膝盖不适者减少时长或选低冲击替代；绳子长度调整到脚踩绳子中间时手柄到腋下高度。",
             "有氧"),
            ("俄罗斯转体", "腹斜肌、核心",
             "俄罗斯转体有效锻炼腹部两侧，塑造腰部线条。",
             "1. 坐在地上，双膝弯曲，脚离地（或踩地降低难度）\n2. 身体后仰约45°，保持背部挺直\n3. 双手握拳或持轻重量，左右旋转躯干\n4. 动作缓慢有控制，感受腹斜肌发力",
             "不要只动手臂不转躯干；下背部保持挺直；有腰椎间盘问题者谨慎。",
             "力量"),
            ("超人式", "竖脊肌、臀大肌",
             "超人式是强化下背部的安全动作，改善腰背健康。",
             "1. 俯卧，双臂向前伸直，双腿向后伸直\n2. 同时抬起双臂、胸部和双腿\n3. 在最高点保持1-2秒\n4. 缓慢下放回到起始位置",
             "不要过度仰头；抬起高度适中即可不用过高；动作缓慢感受背部发力。",
             "力量"),
            ("拉伸-髋屈肌", "髋屈肌",
             "长时间久坐导致髋屈肌紧张，此拉伸有助于缓解。",
             "1. 单膝跪地，另一脚在前呈弓步\n2. 保持上半身直立\n3. 将髋部向前推，感受后腿髋部前侧的拉伸\n4. 保持15-30秒，换腿",
             "不要弓腰；前膝不要超过脚尖；在后膝下垫软垫保护。",
             "柔韧"),
        ]

        for ex in exercises:
            cursor.execute("""
                INSERT INTO exercises
                    (name, target_muscle, description, steps, safety_tips, category, video_url, is_builtin, user_id, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, '', 1, NULL, %s)
            """, (*ex, now))

        # 为核心动作添加教学视频链接
        self._seed_exercise_videos()

        # 体重记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS weight_log (
                id          SERIAL PRIMARY KEY,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                weight      DOUBLE PRECISION NOT NULL,
                recorded_at DATE NOT NULL,
                note        TEXT DEFAULT ''
            )
        """)

        # 训练打卡记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS workout_log (
                id               SERIAL PRIMARY KEY,
                user_id          INTEGER NOT NULL REFERENCES users(id),
                plan_id          INTEGER,
                completed_at     DATE NOT NULL,
                duration_minutes INTEGER DEFAULT 0,
                feeling          INTEGER DEFAULT 3,
                note             TEXT DEFAULT ''
            )
        """)

        # 训练打卡动作详情表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS workout_detail_log (
                id             SERIAL PRIMARY KEY,
                workout_log_id INTEGER NOT NULL REFERENCES workout_log(id) ON DELETE CASCADE,
                exercise_name  VARCHAR(200) NOT NULL,
                actual_sets    INTEGER DEFAULT 0,
                actual_reps    INTEGER DEFAULT 0,
                actual_weight  DOUBLE PRECISION DEFAULT 0
            )
        """)

        self.conn.commit()

    def _seed_exercise_videos(self):
        """为内置动作添加国内教学视频链接（现有动作更新）"""
        videos = {
            # 力量动作 — B站
            "深蹲": "https://search.bilibili.com/all?keyword=深蹲动作教学",
            "硬拉": "https://search.bilibili.com/all?keyword=硬拉动作教学",
            "卧推": "https://search.bilibili.com/all?keyword=卧推动作教学",
            "引体向上": "https://search.bilibili.com/all?keyword=引体向上教学",
            "俯卧撑": "https://search.bilibili.com/all?keyword=俯卧撑动作教学",
            "哑铃弯举": "https://search.bilibili.com/all?keyword=哑铃弯举教学",
            "哑铃推举": "https://search.bilibili.com/all?keyword=哑铃推举教学",
            "平板支撑": "https://search.bilibili.com/all?keyword=平板支撑教学",
            "臀桥": "https://search.bilibili.com/all?keyword=臀桥动作教学",
            "卷腹": "https://search.bilibili.com/all?keyword=卷腹动作教学",
            "保加利亚分腿蹲": "https://search.bilibili.com/all?keyword=保加利亚分腿蹲教学",
            "哑铃划船": "https://search.bilibili.com/all?keyword=哑铃划船教学",
            "三头臂屈伸": "https://search.bilibili.com/all?keyword=三头臂屈伸教学",
            "弓步行走": "https://search.bilibili.com/all?keyword=弓步行走教学",
            "侧平举": "https://search.bilibili.com/all?keyword=侧平举教学",
            "俄罗斯转体": "https://search.bilibili.com/all?keyword=俄罗斯转体教学",
            "超人式": "https://search.bilibili.com/all?keyword=超人式背部训练教学",
            # 有氧动作 — 抖音
            "开合跳": "https://www.douyin.com/search/开合跳教学",
            "波比跳": "https://www.douyin.com/search/波比跳教学",
            "高抬腿": "https://www.douyin.com/search/高抬腿教学",
            "登山跑": "https://www.douyin.com/search/登山跑教学",
            "跳绳": "https://www.douyin.com/search/跳绳教学",
            # 柔韧动作 — 快手
            "拉伸-腿后侧": "https://www.kuaishou.com/search/video?searchKey=拉伸腿后侧",
            "拉伸-胸部": "https://www.kuaishou.com/search/video?searchKey=拉伸胸部",
            "拉伸-背部": "https://www.kuaishou.com/search/video?searchKey=拉伸背部",
            "拉伸-大腿前侧": "https://www.kuaishou.com/search/video?searchKey=拉伸大腿前侧",
            "拉伸-髋屈肌": "https://www.kuaishou.com/search/video?searchKey=拉伸髋屈肌",
        }
        cursor = self.conn.cursor()
        for name, url in videos.items():
            cursor.execute(
                "UPDATE exercises SET video_url = %s WHERE name = %s AND is_builtin = 1",
                (url, name),
            )

    # ============================================================
    # 用户操作
    # ============================================================

    def register_user(self, username: str, password: str) -> tuple:
        username = username.strip()
        if not username or not password:
            return False, "用户名和密码不能为空"
        if len(username) < 2:
            return False, "用户名至少需要2个字符"
        if len(password) < 4:
            return False, "密码至少需要4个字符"

        try:
            cursor = self.conn.cursor()
            hashed = hash_password(password)
            cursor.execute(
                "INSERT INTO users (username, password) VALUES (%s, %s)",
                (username, hashed)
            )
            self.conn.commit()
            return True, "注册成功，请登录"
        except Exception:
            self.conn.rollback()
            return False, "该用户名已被注册，请换一个"

    def verify_login(self, username: str, password: str) -> tuple:
        username = username.strip()
        if not username or not password:
            return False, "请输入用户名和密码", None

        cursor = self.conn.cursor()
        hashed = hash_password(password)
        cursor.execute(
            "SELECT id, username, created_at FROM users WHERE username = %s AND password = %s",
            (username, hashed)
        )
        row = cursor.fetchone()
        if row:
            user_info = {
                "id": row[0], "username": row[1],
                "created_at": row[2].strftime("%Y-%m-%d %H:%M:%S") if row[2] else ""
            }
            return True, "登录成功", user_info
        else:
            return False, "用户名或密码错误", None

    # ============================================================
    # 动作库查询
    # ============================================================

    def get_exercises_for_plan(self) -> list:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT name, target_muscle, description, safety_tips, category, video_url "
            "FROM exercises ORDER BY category, target_muscle"
        )
        return [
            {"name": r[0], "target_muscle": r[1], "description": r[2],
             "safety_tips": r[3], "category": r[4], "video_url": r[5]}
            for r in cursor.fetchall()
        ]

    # ============================================================
    # 身体信息操作
    # ============================================================

    def save_body_info(self, user_id: int, height: float, weight: float,
                       age: int, gender: str, deficit_level: str,
                       goal: str, occupation: str, activity_level: str,
                       intensity_level: str = None) -> tuple:
        try:
            cursor = self.conn.cursor()
            if intensity_level is None:
                intensity_level = deficit_level

            cursor.execute("SELECT id FROM body_info WHERE user_id = %s", (user_id,))
            existing = cursor.fetchone()

            if existing:
                cursor.execute("""
                    UPDATE body_info
                    SET height=%s, weight=%s, age=%s, gender=%s, deficit_level=%s,
                        goal=%s, intensity_level=%s, occupation=%s, activity_level=%s,
                        updated_at=NOW()
                    WHERE user_id=%s
                """, (height, weight, age, gender, deficit_level, goal,
                      intensity_level, occupation, activity_level, user_id))
            else:
                cursor.execute("""
                    INSERT INTO body_info
                        (user_id, height, weight, age, gender, deficit_level,
                         goal, intensity_level, occupation, activity_level)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (user_id, height, weight, age, gender, deficit_level,
                      goal, intensity_level, occupation, activity_level))

            self.conn.commit()
            return True, "身体信息保存成功"
        except Exception as e:
            self.conn.rollback()
            return False, f"保存失败：{e}"

    def get_body_info(self, user_id: int) -> dict | None:
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM body_info WHERE user_id = %s", (user_id,))
        row = cursor.fetchone()
        if row:
            cols = [desc[0] for desc in cursor.description]
            info = dict(zip(cols, row))
            # 转换时间戳为字符串
            if info.get("updated_at"):
                info["updated_at"] = info["updated_at"].strftime("%Y-%m-%d %H:%M:%S")
            return info
        return None

    # ============================================================
    # 训练计划操作
    # ============================================================

    def save_plan(self, user_id: int, plan_data: str) -> tuple:
        try:
            cursor = self.conn.cursor()
            # 删除该用户所有旧计划，确保仅保留最新版本
            cursor.execute("DELETE FROM plans WHERE user_id = %s", (user_id,))
            cursor.execute(
                "INSERT INTO plans (user_id, plan_data) VALUES (%s, %s) RETURNING id",
                (user_id, plan_data)
            )
            plan_id = cursor.fetchone()[0]
            self.conn.commit()
            return True, "计划保存成功", plan_id
        except Exception as e:
            self.conn.rollback()
            return False, f"保存失败：{e}"

    def get_user_plans(self, user_id: int) -> list:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM plans WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,)
        )
        cols = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            results.append(d)
        return results

    def get_latest_plan(self, user_id: int) -> dict | None:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM plans WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
            (user_id,)
        )
        row = cursor.fetchone()
        if row:
            cols = [desc[0] for desc in cursor.description]
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            return d
        return None

    def delete_plan(self, plan_id: int, user_id: int) -> tuple:
        cursor = self.conn.cursor()
        cursor.execute(
            "DELETE FROM plans WHERE id = %s AND user_id = %s",
            (plan_id, user_id)
        )
        self.conn.commit()
        if cursor.rowcount > 0:
            return True, "计划已删除"
        return False, "计划不存在"

    # ============================================================
    # 饮食推荐操作
    # ============================================================

    def save_diet(self, user_id: int, diet_data: str) -> tuple:
        try:
            cursor = self.conn.cursor()
            # 删除该用户所有旧饮食计划，确保仅保留最新版本
            cursor.execute("DELETE FROM diets WHERE user_id = %s", (user_id,))
            cursor.execute(
                "INSERT INTO diets (user_id, diet_data) VALUES (%s, %s)",
                (user_id, diet_data)
            )
            self.conn.commit()
            return True, "食谱保存成功"
        except Exception as e:
            self.conn.rollback()
            return False, f"保存失败：{e}"

    def get_latest_diet(self, user_id: int) -> dict | None:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM diets WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
            (user_id,)
        )
        row = cursor.fetchone()
        if row:
            cols = [desc[0] for desc in cursor.description]
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            return d
        return None

    # ============================================================
    # 动作库操作
    # ============================================================

    def get_all_exercises(self) -> list:
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM exercises ORDER BY category, name")
        cols = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            results.append(d)
        return results

    def get_builtin_exercises(self) -> list:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM exercises WHERE is_builtin = 1 ORDER BY category, name"
        )
        cols = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            results.append(d)
        return results

    def get_user_exercises(self, user_id: int) -> list:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM exercises WHERE is_builtin = 0 AND user_id = %s ORDER BY name",
            (user_id,)
        )
        cols = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            results.append(d)
        return results

    def add_user_exercise(self, user_id: int, name: str, target_muscle: str,
                          description: str, steps: str, safety_tips: str,
                          category: str, video_url: str = "") -> tuple:
        if not name.strip() or not target_muscle.strip() or not description.strip():
            return False, "动作名称、目标肌群和描述不能为空"
        if not is_allowed_video_url(video_url):
            return False, "教学视频仅支持抖音、哔哩哔哩、快手等国内平台链接"

        try:
            cursor = self.conn.cursor()
            cursor.execute("""
                INSERT INTO exercises
                    (name, target_muscle, description, steps, safety_tips, category, video_url, is_builtin, user_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s)
            """, (name.strip(), target_muscle.strip(), description.strip(),
                  steps.strip(), safety_tips.strip(), category,
                  video_url.strip() if video_url else "",
                  user_id))
            self.conn.commit()
            return True, "动作添加成功"
        except Exception as e:
            self.conn.rollback()
            return False, f"添加失败：{e}"

    def update_exercise_video(self, exercise_id: int, video_url: str) -> tuple:
        """更新某个动作的教学视频链接"""
        if not is_allowed_video_url(video_url):
            return False, "教学视频仅支持抖音、哔哩哔哩、快手等国内平台链接"
        try:
            cursor = self.conn.cursor()
            cursor.execute("UPDATE exercises SET video_url = %s WHERE id = %s",
                           (video_url.strip() if video_url else "", exercise_id))
            self.conn.commit()
            return True, "视频链接已更新"
        except Exception as e:
            self.conn.rollback()
            return False, f"更新失败：{e}"

    def search_exercises(self, keyword: str) -> list:
        cursor = self.conn.cursor()
        kw = f"%{keyword}%"
        cursor.execute("""
            SELECT * FROM exercises
            WHERE name LIKE %s OR target_muscle LIKE %s OR description LIKE %s
            ORDER BY category, name
        """, (kw, kw, kw))
        cols = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            results.append(d)
        return results

    def delete_exercise(self, exercise_id: int, user_id: int) -> tuple:
        cursor = self.conn.cursor()
        cursor.execute("SELECT is_builtin FROM exercises WHERE id = %s", (exercise_id,))
        row = cursor.fetchone()
        if not row:
            return False, "动作不存在"
        if row[0] == 1:
            return False, "内置动作不可删除"

        cursor.execute(
            "DELETE FROM exercises WHERE id = %s AND user_id = %s AND is_builtin = 0",
            (exercise_id, user_id)
        )
        self.conn.commit()
        if cursor.rowcount > 0:
            return True, "动作已删除"
        return False, "无权限删除此动作"

    # ============================================================
    # 饮食偏好
    # ============================================================

    def save_dietary_prefs(self, user_id: int, prefs: dict) -> tuple:
        """保存用户饮食偏好（JSON 格式）"""
        import json
        try:
            cursor = self.conn.cursor()
            prefs_json = json.dumps(prefs, ensure_ascii=False)
            cursor.execute(
                "UPDATE body_info SET dietary_prefs = %s WHERE user_id = %s",
                (prefs_json, user_id)
            )
            self.conn.commit()
            return True, "饮食偏好已保存"
        except Exception as e:
            self.conn.rollback()
            return False, f"保存饮食偏好失败: {e}"

    def get_dietary_prefs(self, user_id: int) -> dict:
        """获取用户饮食偏好，返回 dict，无数据返回空 dict"""
        import json
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT dietary_prefs FROM body_info WHERE user_id = %s",
            (user_id,)
        )
        row = cursor.fetchone()
        if row and row[0]:
            try:
                return json.loads(row[0])
            except (json.JSONDecodeError, TypeError):
                return {}
        return {}

    # ============================================================
    # 引导向导状态
    # ============================================================

    def set_onboarding_completed(self, user_id: int) -> tuple:
        """标记用户已完成引导向导"""
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                "UPDATE body_info SET onboarding_completed = 1 WHERE user_id = %s",
                (user_id,)
            )
            self.conn.commit()
            return True, "引导完成状态已更新"
        except Exception as e:
            self.conn.rollback()
            return False, f"更新引导状态失败: {e}"

    def is_onboarding_completed(self, user_id: int) -> bool:
        """检查用户是否已完成引导向导"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT onboarding_completed FROM body_info WHERE user_id = %s",
            (user_id,)
        )
        row = cursor.fetchone()
        return bool(row and row[0])

    # ============================================================
    # 体重记录
    # ============================================================

    def add_weight_log(self, user_id: int, weight: float,
                       recorded_at: str, note: str = "") -> tuple:
        """添加体重记录，返回 (success, message, log_id)"""
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                """INSERT INTO weight_log (user_id, weight, recorded_at, note)
                   VALUES (%s, %s, %s, %s) RETURNING id""",
                (user_id, weight, recorded_at, note)
            )
            self.conn.commit()
            log_id = cursor.fetchone()[0]
            return True, "体重记录已添加", log_id
        except Exception as e:
            self.conn.rollback()
            return False, f"添加体重记录失败: {e}", 0

    def get_weight_history(self, user_id: int,
                           limit: int = 100, offset: int = 0) -> list:
        """获取用户体重历史记录，按日期倒序"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, weight, recorded_at, note
               FROM weight_log
               WHERE user_id = %s
               ORDER BY recorded_at DESC
               LIMIT %s OFFSET %s""",
            (user_id, limit, offset)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "weight": r[1],
                "recorded_at": r[2].strftime("%Y-%m-%d") if hasattr(r[2], 'strftime') else str(r[2]),
                "note": r[3],
            }
            for r in rows
        ]

    def get_weight_logs_in_range(self, user_id: int,
                                  start_date: str, end_date: str) -> list:
        """获取日期范围内的体重记录，按日期升序"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, weight, recorded_at, note
               FROM weight_log
               WHERE user_id = %s AND recorded_at >= %s AND recorded_at <= %s
               ORDER BY recorded_at ASC""",
            (user_id, start_date, end_date)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "weight": r[1],
                "recorded_at": r[2].strftime("%Y-%m-%d") if hasattr(r[2], 'strftime') else str(r[2]),
                "note": r[3],
            }
            for r in rows
        ]

    def delete_weight_log(self, log_id: int, user_id: int) -> tuple:
        """删除体重记录"""
        cursor = self.conn.cursor()
        cursor.execute(
            "DELETE FROM weight_log WHERE id = %s AND user_id = %s",
            (log_id, user_id)
        )
        self.conn.commit()
        if cursor.rowcount > 0:
            return True, "体重记录已删除"
        return False, "记录不存在或无权限"

    # ============================================================
    # 训练打卡记录
    # ============================================================

    def add_workout_log(self, user_id: int, completed_at: str,
                        plan_id: int = None, duration_minutes: int = 0,
                        feeling: int = 3, note: str = "") -> tuple:
        """添加训练打卡记录，返回 (success, message, log_id)"""
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                """INSERT INTO workout_log
                   (user_id, plan_id, completed_at, duration_minutes, feeling, note)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                (user_id, plan_id, completed_at, duration_minutes, feeling, note)
            )
            self.conn.commit()
            log_id = cursor.fetchone()[0]
            return True, "打卡记录已保存", log_id
        except Exception as e:
            self.conn.rollback()
            return False, f"保存打卡记录失败: {e}", 0

    def get_workout_history(self, user_id: int,
                            limit: int = 50, offset: int = 0) -> list:
        """获取用户训练打卡历史，按日期倒序"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, plan_id, completed_at, duration_minutes, feeling, note
               FROM workout_log
               WHERE user_id = %s
               ORDER BY completed_at DESC
               LIMIT %s OFFSET %s""",
            (user_id, limit, offset)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "plan_id": r[1],
                "completed_at": r[2].strftime("%Y-%m-%d") if hasattr(r[2], 'strftime') else str(r[2]),
                "duration_minutes": r[3],
                "feeling": r[4],
                "note": r[5],
            }
            for r in rows
        ]

    def get_workout_logs_in_range(self, user_id: int,
                                   start_date: str, end_date: str) -> list:
        """获取日期范围内的打卡记录，按日期升序"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, plan_id, completed_at, duration_minutes, feeling, note
               FROM workout_log
               WHERE user_id = %s AND completed_at >= %s AND completed_at <= %s
               ORDER BY completed_at ASC""",
            (user_id, start_date, end_date)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "plan_id": r[1],
                "completed_at": r[2].strftime("%Y-%m-%d") if hasattr(r[2], 'strftime') else str(r[2]),
                "duration_minutes": r[3],
                "feeling": r[4],
                "note": r[5],
            }
            for r in rows
        ]

    def get_workout_dates(self, user_id: int,
                          start_date: str, end_date: str) -> set:
        """获取日期范围内有打卡的日期集合"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT DISTINCT completed_at
               FROM workout_log
               WHERE user_id = %s AND completed_at >= %s AND completed_at <= %s""",
            (user_id, start_date, end_date)
        )
        return {r[0].strftime("%Y-%m-%d") if hasattr(r[0], 'strftime') else str(r[0])
                for r in cursor.fetchall()}

    def delete_workout_log(self, log_id: int, user_id: int) -> tuple:
        """删除训练打卡记录（级联删除详情）"""
        cursor = self.conn.cursor()
        cursor.execute(
            "DELETE FROM workout_detail_log WHERE workout_log_id = %s",
            (log_id,)
        )
        cursor.execute(
            "DELETE FROM workout_log WHERE id = %s AND user_id = %s",
            (log_id, user_id)
        )
        self.conn.commit()
        if cursor.rowcount > 0:
            return True, "打卡记录已删除"
        return False, "记录不存在或无权限"

    def toggle_workout_checkin(self, user_id: int, plan_id: int,
                                date_str: str, duration_minutes: int = 0):
        """切换训练打卡状态：如已有记录则删除，无记录则新建。
        返回 (success, message, is_checked_in)"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id FROM workout_log
               WHERE user_id = %s AND plan_id = %s AND completed_at = %s""",
            (user_id, plan_id, date_str)
        )
        existing = cursor.fetchone()
        if existing:
            log_id = existing[0]
            cursor.execute(
                "DELETE FROM workout_detail_log WHERE workout_log_id = %s", (log_id,)
            )
            cursor.execute(
                "DELETE FROM workout_log WHERE id = %s", (log_id,)
            )
            self.conn.commit()
            return True, "已取消打卡", False
        else:
            try:
                cursor.execute(
                    """INSERT INTO workout_log
                       (user_id, plan_id, completed_at, duration_minutes, feeling, note)
                       VALUES (%s, %s, %s, %s, 3, '')""",
                    (user_id, plan_id, date_str, duration_minutes)
                )
                self.conn.commit()
                return True, "打卡成功", True
            except Exception as e:
                self.conn.rollback()
                return False, f"打卡失败: {e}", False

    def get_checkin_streak(self, user_id: int) -> int:
        """计算用户连续打卡天数（从今天往前数，含今天）"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT completed_at FROM workout_log
               WHERE user_id = %s
               ORDER BY completed_at DESC""",
            (user_id,)
        )
        rows = cursor.fetchall()
        if not rows:
            return 0

        from datetime import date, timedelta
        today = date.today()
        today_str = today.isoformat()
        today_checked = any(r[0] == today_str for r in rows)

        if not today_checked:
            yesterday_str = (today - timedelta(days=1)).isoformat()
            if not any(r[0] == yesterday_str for r in rows):
                return 0
            check_date = today - timedelta(days=1)
        else:
            check_date = today

        streak = 0
        date_set = {r[0] for r in rows}
        while check_date.isoformat() in date_set:
            streak += 1
            check_date -= timedelta(days=1)
        return streak

    def get_checkin_dates_range(self, user_id: int, start_date: str,
                                 end_date: str, plan_id: int = None) -> set:
        """获取指定日期范围内已打卡的日期集合。plan_id 可选，用于隔离不同周期的打卡"""
        cursor = self.conn.cursor()
        if plan_id is not None:
            cursor.execute(
                """SELECT completed_at FROM workout_log
                   WHERE user_id = %s AND plan_id = %s AND completed_at >= %s AND completed_at <= %s""",
                (user_id, plan_id, start_date, end_date)
            )
        else:
            cursor.execute(
                """SELECT completed_at FROM workout_log
                   WHERE user_id = %s AND completed_at >= %s AND completed_at <= %s""",
                (user_id, start_date, end_date)
            )
        return {r[0] for r in cursor.fetchall()}

    def get_all_time_checkin_count(self, user_id: int) -> int:
        """累计总打卡次数"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM workout_log WHERE user_id = %s",
            (user_id,)
        )
        return cursor.fetchone()[0]

    # ============================================================
    # 打卡动作详情
    # ============================================================

    def add_workout_detail(self, workout_log_id: int, exercise_name: str,
                           actual_sets: int = 0, actual_reps: int = 0,
                           actual_weight: float = 0.0) -> tuple:
        """添加单次打卡的动作详情"""
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                """INSERT INTO workout_detail_log
                   (workout_log_id, exercise_name, actual_sets, actual_reps, actual_weight)
                   VALUES (%s, %s, %s, %s, %s)""",
                (workout_log_id, exercise_name, actual_sets, actual_reps, actual_weight)
            )
            self.conn.commit()
            return True, "动作详情已保存"
        except Exception as e:
            self.conn.rollback()
            return False, f"保存动作详情失败: {e}"

    def get_workout_details(self, workout_log_id: int) -> list:
        """获取某次打卡的所有动作详情"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, exercise_name, actual_sets, actual_reps, actual_weight
               FROM workout_detail_log
               WHERE workout_log_id = %s
               ORDER BY id ASC""",
            (workout_log_id,)
        )
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "exercise_name": r[1],
                "actual_sets": r[2],
                "actual_reps": r[3],
                "actual_weight": r[4],
            }
            for r in rows
        ]

    # ============================================================
    # 训练统计
    # ============================================================

    def get_workout_stats(self, user_id: int) -> dict:
        """获取用户训练统计数据"""
        cursor = self.conn.cursor()

        # 总训练次数
        cursor.execute(
            "SELECT COUNT(*) FROM workout_log WHERE user_id = %s",
            (user_id,)
        )
        total_workouts = cursor.fetchone()[0]

        # 本周训练天数
        cursor.execute(
            """SELECT COUNT(DISTINCT completed_at)
               FROM workout_log
               WHERE user_id = %s AND completed_at >= CURRENT_DATE - INTERVAL '7 days'""",
            (user_id,)
        )
        workouts_this_week = cursor.fetchone()[0]

        # 本月训练天数
        cursor.execute(
            """SELECT COUNT(DISTINCT completed_at)
               FROM workout_log
               WHERE user_id = %s AND completed_at >= date_trunc('month', CURRENT_DATE)""",
            (user_id,)
        )
        workouts_this_month = cursor.fetchone()[0]

        # 总训练时长（分钟）
        cursor.execute(
            "SELECT COALESCE(SUM(duration_minutes), 0) FROM workout_log WHERE user_id = %s",
            (user_id,)
        )
        total_duration = cursor.fetchone()[0]

        # 连续打卡天数
        cursor.execute(
            """SELECT DISTINCT completed_at FROM workout_log
               WHERE user_id = %s
               ORDER BY completed_at DESC
               LIMIT 90""",
            (user_id,)
        )
        from datetime import date, timedelta
        dates = [r[0].strftime("%Y-%m-%d") if hasattr(r[0], 'strftime') else str(r[0])
                 for r in cursor.fetchall()]
        streak = 0
        if dates:
            today = date.today()
            check_date = today
            date_set = set(dates)
            if str(today) not in date_set:
                check_date = today - timedelta(days=1)
            while str(check_date) in date_set:
                streak += 1
                check_date -= timedelta(days=1)

        # 最常训练动作 Top 10
        cursor.execute(
            """SELECT d.exercise_name, COUNT(*) as cnt
               FROM workout_detail_log d
               JOIN workout_log w ON d.workout_log_id = w.id
               WHERE w.user_id = %s
               GROUP BY d.exercise_name
               ORDER BY cnt DESC
               LIMIT 10""",
            (user_id,)
        )
        top_exercises = [{"name": r[0], "count": r[1]} for r in cursor.fetchall()]

        return {
            "total_workouts": total_workouts,
            "workouts_this_week": workouts_this_week,
            "workouts_this_month": workouts_this_month,
            "total_duration_minutes": total_duration,
            "streak_days": streak,
            "top_exercises": top_exercises,
        }

    # ============================================================
    # 饮食打卡记录
    # ============================================================

    def toggle_diet_checkin(self, user_id: int, date_str: str,
                            meal_key: str, diet_plan_id: int = None) -> tuple:
        """切换某餐打卡状态。返回 (success, message, is_checked_in)"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT id, completed FROM diet_log
               WHERE user_id = %s AND date_str = %s AND meal_key = %s""",
            (user_id, date_str, meal_key)
        )
        existing = cursor.fetchone()

        if existing and existing[1] == 1:
            cursor.execute(
                "UPDATE diet_log SET completed = 0, created_at = NOW() WHERE id = %s",
                (existing[0],)
            )
            self.conn.commit()
            return True, "已取消打卡", False
        elif existing:
            cursor.execute(
                "UPDATE diet_log SET completed = 1, created_at = NOW() WHERE id = %s",
                (existing[0],)
            )
            self.conn.commit()
            return True, "打卡成功", True
        else:
            try:
                cursor.execute(
                    """INSERT INTO diet_log (user_id, diet_plan_id, date_str, meal_key, completed)
                       VALUES (%s, %s, %s, %s, 1)""",
                    (user_id, diet_plan_id, date_str, meal_key)
                )
                self.conn.commit()
                return True, "打卡成功", True
            except Exception as e:
                self.conn.rollback()
                return False, f"打卡失败: {e}", False

    def get_diet_checkins(self, user_id: int, date_str: str) -> dict:
        """获取某天所有餐的打卡状态"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT meal_key, completed FROM diet_log
               WHERE user_id = %s AND date_str = %s""",
            (user_id, date_str)
        )
        result = {}
        for row in cursor.fetchall():
            result[row[0]] = bool(row[1])
        return result

    def get_diet_checkins_range(self, user_id: int, start_date: str,
                                 end_date: str) -> dict:
        """获取日期范围内每天的打卡状态"""
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT date_str, meal_key, completed FROM diet_log
               WHERE user_id = %s AND date_str >= %s AND date_str <= %s""",
            (user_id, start_date, end_date)
        )
        result = {}
        for row in cursor.fetchall():
            d = row[0]
            if d not in result:
                result[d] = {}
            result[d][row[1]] = bool(row[2])
        return result

    def get_weekly_diet_stats(self, user_id: int, monday_str: str,
                               sunday_str: str) -> dict:
        """获取本周饮食统计数据"""
        checkins = self.get_diet_checkins_range(user_id, monday_str, sunday_str)

        from datetime import date, timedelta
        start = date.fromisoformat(monday_str)
        end = date.fromisoformat(sunday_str)

        total_days = 0
        completed_days = 0
        daily_summary = {}

        current = start
        while current <= end:
            ds = current.isoformat()
            day_checkins = checkins.get(ds, {})
            main_meals = {"breakfast", "lunch", "dinner"}
            completed_meals = sum(1 for m in main_meals if day_checkins.get(m, False))
            all_done = completed_meals == 3
            total_days += 1
            if all_done:
                completed_days += 1
            daily_summary[ds] = {
                "completed_meals": completed_meals,
                "total_meals": 3,
                "all_done": all_done,
            }
            current += timedelta(days=1)

        completion_pct = round(completed_days / total_days * 100, 1) if total_days > 0 else 0

        return {
            "total_days": total_days,
            "completed_days": completed_days,
            "completion_pct": completion_pct,
            "daily_summary": daily_summary,
        }

    # ============================================================
    # 关闭连接
    # ============================================================

    def close(self):
        if self.conn:
            self.conn.close()
