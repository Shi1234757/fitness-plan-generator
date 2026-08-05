# 健身计划生成器 — 技术规范

## 1. 技术栈
| 层级 | 技术 | 说明 |
|------|------|------|
| 语言 | Python 3.11+ | 稳定版本，Windows 兼容性好 |
| GUI 框架 | Tkinter + ttk | Python 原生 GUI，无需额外安装 |
| 数据库 | SQLite 3 | 轻量级本地数据库，零配置 |
| 打包工具 | PyInstaller | 打包为独立 .exe |

## 2. 项目结构
```
fitness-plan-generator/
├── main.py              # 程序入口
├── config.py            # 全局配置（配色、常量等）
├── requirements.txt     # Python 依赖
├── build.spec           # PyInstaller 打包配置
├── db/
│   ├── __init__.py
│   └── database.py      # 数据库初始化与操作
├── auth/
│   ├── __init__.py
│   └── auth.py          # 注册/登录逻辑
├── views/
│   ├── __init__.py
│   ├── login_view.py    # 登录页面
│   ├── register_view.py # 注册页面
│   ├── main_view.py     # 主面板
│   ├── body_info_view.py# 身体信息录入
│   ├── plan_view.py     # 计划展示
│   ├── diet_view.py     # 饮食推荐
│   ├── exercise_view.py # 动作库
│   └── history_view.py  # 历史记录
├── engine/
│   ├── __init__.py
│   ├── plan_generator.py# 训练计划生成引擎
│   └── diet_generator.py# 饮食推荐引擎
├── data/
│   ├── __init__.py
│   └── exercises.py     # 内置动作数据
├── assets/              # 静态资源（如有图标等）
├── docs/                # 项目文档
└── dev-log/             # 开发日志
```

## 3. 数据库设计

### 3.1 users 用户表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增ID |
| username | TEXT UNIQUE | 用户名 |
| password | TEXT | SHA-256 哈希密码 |
| created_at | TEXT | 创建时间 |

### 3.2 body_info 身体信息表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增ID |
| user_id | INTEGER FK | 关联用户 |
| height | REAL | 身高(cm) |
| weight | REAL | 体重(kg) |
| age | INTEGER | 年龄 |
| occupation | TEXT | 职业 |
| activity_level | TEXT | 运动量分档 |
| updated_at | TEXT | 更新时间 |

### 3.3 plans 训练计划表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增ID |
| user_id | INTEGER FK | 关联用户 |
| plan_data | TEXT | JSON 格式计划内容 |
| created_at | TEXT | 生成时间 |

### 3.4 exercises 动作库表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增ID |
| name | TEXT | 动作名称 |
| target_muscle | TEXT | 目标肌群 |
| description | TEXT | 动作描述 |
| steps | TEXT | 动作要领步骤 |
| safety_tips | TEXT | 防受伤指南 |
| category | TEXT | 分类（力量/有氧/柔韧） |
| is_builtin | INTEGER | 是否内置（0=用户添加） |
| user_id | INTEGER FK | 创建者（内置为NULL） |

## 4. 密码安全
- 使用 `hashlib` SHA-256 + 固定 salt 哈希存储密码
- 明文密码不落盘

## 5. 打包配置
- PyInstaller 单文件模式 (--onefile)
- 打包后 .exe 文件约 15-25MB
- 包含 Python 运行时，用户无需安装 Python
