"""
更新后的 config.py（含所有国内大模型 API Key）
完整替换 gateway/app/core/config.py
"""
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── 基础 ──────────────────────────────────────────────
    APP_ENV: str = "development"
    APP_SECRET_KEY: str = "change-me"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: List[str] = ["*"]

    # ── 数据库 ────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://selfmedia:password@postgres:5432/selfmedia"
    REDIS_URL: str = "redis://:password@redis:6379/0"

    # ── Celery ────────────────────────────────────────────
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""

    # ── AiToEarn ─────────────────────────────────────────
    AITOEARN_BASE_URL: str = "http://aitoearn-server:3002"
    AITOEARN_API_KEY: str = ""
    AITOEARN_CHANNEL_URL: str = "http://aitoearn-channel:7001"

    # ── MoneyPrinterPlus ─────────────────────────────────
    MPP_BASE_URL: str = "http://moneyprinterplus:8501"
    MPP_API_KEY: str = ""

    # ── MediaCrawler ─────────────────────────────────────
    MEDIACRAWLER_BASE_URL: str = "http://mediacrawler:8080"

    # ════════════════════════════════════════════════════
    # 国内大模型 API Keys（至少配置一个）
    # ════════════════════════════════════════════════════

    # Kimi (月之暗面) - https://platform.moonshot.cn/
    MOONSHOT_API_KEY: str = ""

    # 智谱 GLM / Z.AI - https://z.ai/
    ZAI_API_KEY: str = ""
    # 也兼容旧的 bigmodel.cn API Key
    ZHIPUAI_API_KEY: str = ""

    # MiniMax - https://platform.minimax.io/
    MINIMAX_API_KEY: str = ""

    # 通义千问 (阿里云百炼) - https://bailian.console.aliyun.com/
    DASHSCOPE_API_KEY: str = ""

    # ── 国际模型（可选）──────────────────────────────────
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    # ── 默认 LLM 配置 ─────────────────────────────────────
    # 首选提供商（留空则按内容类型自动路由）
    DEFAULT_LLM_PROVIDER: str = ""
    DEFAULT_LLM_MODEL: str = ""

    # ── OpenClaw ─────────────────────────────────────────
    OPENCLAW_API_KEY: str = ""
    OPENCLAW_BASE_URL: str = "https://api.openclaw.ai"

    # ── 品牌配置 ──────────────────────────────────────────
    BRAND_TONE: str = "专业、实用、亲切"
    BRAND_NAME: str = ""
    BRAND_PRODUCT_KEYWORDS: str = ""

    # ── 飞书 ──────────────────────────────────────────────
    FEISHU_APP_ID: str = ""
    FEISHU_APP_SECRET: str = ""
    FEISHU_ENCRYPT_KEY: str = ""
    FEISHU_VERIFICATION_TOKEN: str = ""
    FEISHU_REPORT_CHAT_IDS: str = ""

    # ── 钉钉 ──────────────────────────────────────────────
    DINGTALK_APP_KEY: str = ""
    DINGTALK_APP_SECRET: str = ""
    DINGTALK_WEBHOOK_URL: str = ""
    DINGTALK_SECRET: str = ""

    # ── 微信公众号 ────────────────────────────────────────
    WECHAT_APP_ID: str = ""
    WECHAT_APP_SECRET: str = ""

    # ── 平台 Cookie ───────────────────────────────────────
    XHS_COOKIE: str = ""
    DOUYIN_COOKIE: str = ""
    BILIBILI_COOKIE: str = ""
    ZHIHU_COOKIE: str = ""
    WEIBO_COOKIE: str = ""

    # ── 存储 ──────────────────────────────────────────────
    STORAGE_TYPE: str = "local"
    LOCAL_MEDIA_PATH: str = "/data/media"

    # ── 告警 ──────────────────────────────────────────────
    ALERT_DROP_THRESHOLD: int = 30
    PUBLISH_RETRY_MAX: int = 3
    PUBLISH_RETRY_DELAY: int = 300

    @field_validator("CELERY_BROKER_URL", mode="before")
    @classmethod
    def set_celery_broker(cls, v, info):
        return v or info.data.get("REDIS_URL", "").replace("/0", "/1")

    @field_validator("CELERY_RESULT_BACKEND", mode="before")
    @classmethod
    def set_celery_backend(cls, v, info):
        return v or info.data.get("REDIS_URL", "").replace("/0", "/2")

    @property
    def feishu_chat_ids(self) -> List[str]:
        return [x.strip() for x in self.FEISHU_REPORT_CHAT_IDS.split(",") if x.strip()]

    @property
    def brand_keywords(self) -> List[str]:
        return [x.strip() for x in self.BRAND_PRODUCT_KEYWORDS.split(",") if x.strip()]


settings = Settings()
