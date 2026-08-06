-- ============================================================
-- 健身计划生成器：Web 版数据库迁移脚本
-- 阶段一：多用户认证骨架
-- ============================================================

-- 1. 确保 users 表存在（PostgreSQL）
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(64) UNIQUE NOT NULL,
    password VARCHAR(128) NOT NULL,          -- bcrypt 哈希约 60 字符，留 128 余量
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 密码字段扩容（兼容 bcrypt）
--    SQLite 不支持 ALTER TYPE，忽略即可
DO $$
BEGIN
    ALTER TABLE users ALTER COLUMN password TYPE VARCHAR(128);
EXCEPTION WHEN OTHERS THEN
    -- 忽略不支持 ALTER TYPE 的数据库
END $$;

-- 3. settings 表添加 user_id（多用户隔离）
--    如果 settings 表尚不存在，先创建
CREATE TABLE IF NOT EXISTS settings (
    key VARCHAR(64) PRIMARY KEY,
    value TEXT
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'settings' AND column_name = 'user_id'
    ) THEN
        ALTER TABLE settings ADD COLUMN user_id INTEGER REFERENCES users(id);
    END IF;
END $$;

-- 4. 索引优化
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_settings_user_id ON settings(user_id);
