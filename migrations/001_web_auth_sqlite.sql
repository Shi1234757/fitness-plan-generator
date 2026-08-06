-- ============================================================
-- 健身计划生成器：Web 版数据库迁移脚本（SQLite 版）
-- 阶段一：多用户认证骨架
-- ============================================================

-- 1. 确保 users 表存在
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,                  -- bcrypt 哈希约 60 字符
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 确保 settings 表存在 + user_id 列
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- SQLite 不支持 IF NOT EXISTS for ALTER TABLE，用 PRAGMA 检查
-- 仅在新数据库时通过代码检查，这里记录意图：
-- ALTER TABLE settings ADD COLUMN user_id INTEGER REFERENCES users(id);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_settings_user_id ON settings(user_id);
