-- PostgreSQL 初始化脚本（与 ORM 模型同步）
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- contents 表
CREATE TABLE IF NOT EXISTS contents (
    id               VARCHAR(36) PRIMARY KEY,
    title            VARCHAR(500) NOT NULL,
    content_type     VARCHAR(50)  NOT NULL,
    body             TEXT,
    cover_image_url  VARCHAR(2000),
    status           VARCHAR(20)  DEFAULT 'generating',
    word_count       INTEGER,
    topic            VARCHAR(500),
    keywords         JSONB        DEFAULT '[]',
    target_platforms JSONB        DEFAULT '[]',
    brand_tone       VARCHAR(50),
    extra_instructions TEXT,
    llm_provider     VARCHAR(50),
    llm_model        VARCHAR(100),
    llm_input_tokens  INTEGER     DEFAULT 0,
    llm_output_tokens INTEGER     DEFAULT 0,
    llm_cost_cny     FLOAT        DEFAULT 0,
    created_at       TIMESTAMPTZ  DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_contents_status       ON contents(status);
CREATE INDEX IF NOT EXISTS idx_contents_created_at   ON contents(created_at);
CREATE INDEX IF NOT EXISTS idx_contents_content_type ON contents(content_type);

-- publish_tasks 表
CREATE TABLE IF NOT EXISTS publish_tasks (
    id                  VARCHAR(36) PRIMARY KEY,
    content_id          VARCHAR(36) REFERENCES contents(id),
    platform            VARCHAR(50) NOT NULL,
    status              VARCHAR(20) DEFAULT 'pending',
    schedule_time       TIMESTAMPTZ,
    cover_image_url     VARCHAR(2000),
    tags                JSONB       DEFAULT '[]',
    location            VARCHAR(200),
    platform_post_id    VARCHAR(200),
    platform_post_url   VARCHAR(2000),
    aitoearn_task_id    VARCHAR(200),
    error_message       TEXT,
    retry_count         INTEGER     DEFAULT 0,
    published_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_publish_tasks_content_id ON publish_tasks(content_id);
CREATE INDEX IF NOT EXISTS idx_publish_tasks_status     ON publish_tasks(status);
CREATE INDEX IF NOT EXISTS idx_publish_tasks_platform   ON publish_tasks(platform);
CREATE INDEX IF NOT EXISTS idx_publish_tasks_schedule   ON publish_tasks(schedule_time);

-- analytics 表
CREATE TABLE IF NOT EXISTS analytics (
    id               VARCHAR(36) PRIMARY KEY,
    platform         VARCHAR(50) NOT NULL,
    content_id       VARCHAR(36) REFERENCES contents(id),
    stat_date        TIMESTAMPTZ NOT NULL,
    views            BIGINT      DEFAULT 0,
    plays            BIGINT      DEFAULT 0,
    likes            INTEGER     DEFAULT 0,
    comments         INTEGER     DEFAULT 0,
    shares           INTEGER     DEFAULT 0,
    favorites        INTEGER     DEFAULT 0,
    followers_gained INTEGER     DEFAULT 0,
    completion_rate  FLOAT,
    raw_data         JSONB,
    created_at       TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (platform, content_id, stat_date)
);
CREATE INDEX IF NOT EXISTS idx_analytics_platform_date ON analytics(platform, stat_date);
CREATE INDEX IF NOT EXISTS idx_analytics_content_id    ON analytics(content_id);

-- llm_usage_logs 表
CREATE TABLE IF NOT EXISTS llm_usage_logs (
    id            VARCHAR(36) PRIMARY KEY,
    content_id    VARCHAR(36) REFERENCES contents(id),
    provider      VARCHAR(50)  NOT NULL,
    model         VARCHAR(100) NOT NULL,
    operation     VARCHAR(50),
    input_tokens  INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cost_cny      FLOAT   DEFAULT 0,
    latency_ms    INTEGER,
    success       BOOLEAN DEFAULT TRUE,
    error_message TEXT,
    created_at    TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_llm_logs_provider   ON llm_usage_logs(provider);
CREATE INDEX IF NOT EXISTS idx_llm_logs_created_at ON llm_usage_logs(created_at);
