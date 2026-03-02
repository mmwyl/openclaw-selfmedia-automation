"""
数据库 ORM 模型
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Float,
    ForeignKey, Index, Integer, String, Text, func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid():
    return str(uuid.uuid4())


# ─────────────────────────────────────────────────────────
# 内容表
# ─────────────────────────────────────────────────────────
class Content(Base):
    __tablename__ = "contents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    title = Column(String(500), nullable=False)
    content_type = Column(String(50), nullable=False)   # article/xhs_post/video_script/short_video
    body = Column(Text)                                  # 生成的正文（Markdown）
    cover_image_url = Column(String(2000))
    status = Column(String(20), default="generating")   # generating/ready/failed

    # 元数据
    word_count = Column(Integer)
    topic = Column(String(500))
    keywords = Column(JSONB, default=list)               # ["关键词1", "关键词2"]
    target_platforms = Column(JSONB, default=list)       # ["wechat", "zhihu"]
    brand_tone = Column(String(50))
    extra_instructions = Column(Text)

    # LLM 用量记录
    llm_provider = Column(String(50))
    llm_model = Column(String(100))
    llm_input_tokens = Column(Integer, default=0)
    llm_output_tokens = Column(Integer, default=0)
    llm_cost_cny = Column(Float, default=0.0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # 关联
    publish_tasks = relationship("PublishTask", back_populates="content", lazy="selectin")

    __table_args__ = (
        Index("idx_contents_status", "status"),
        Index("idx_contents_created_at", "created_at"),
        Index("idx_contents_content_type", "content_type"),
    )


# ─────────────────────────────────────────────────────────
# 发布任务表
# ─────────────────────────────────────────────────────────
class PublishTask(Base):
    __tablename__ = "publish_tasks"

    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    content_id = Column(UUID(as_uuid=False), ForeignKey("contents.id"), nullable=False)
    platform = Column(String(50), nullable=False)
    status = Column(String(20), default="pending")      # pending/publishing/success/failed/scheduled

    # 发布选项
    schedule_time = Column(DateTime(timezone=True))     # NULL = 立即发布
    cover_image_url = Column(String(2000))
    tags = Column(JSONB, default=list)
    location = Column(String(200))

    # 结果
    platform_post_id = Column(String(200))              # 平台返回的内容 ID
    platform_post_url = Column(String(2000))            # 发布后的链接
    aitoearn_task_id = Column(String(200))              # AiToEarn 侧的任务 ID
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)

    published_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # 关联
    content = relationship("Content", back_populates="publish_tasks")

    __table_args__ = (
        Index("idx_publish_tasks_content_id", "content_id"),
        Index("idx_publish_tasks_status", "status"),
        Index("idx_publish_tasks_platform", "platform"),
        Index("idx_publish_tasks_schedule", "schedule_time"),
    )


# ─────────────────────────────────────────────────────────
# 运营数据表
# ─────────────────────────────────────────────────────────
class Analytics(Base):
    __tablename__ = "analytics"

    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    platform = Column(String(50), nullable=False)
    content_id = Column(UUID(as_uuid=False), ForeignKey("contents.id"), nullable=True)
    stat_date = Column(DateTime(timezone=True), nullable=False)  # 统计日期

    # 核心指标
    views = Column(BigInteger, default=0)        # 阅读/播放量
    plays = Column(BigInteger, default=0)        # 视频播放（与 views 区分）
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    favorites = Column(Integer, default=0)
    followers_gained = Column(Integer, default=0)
    completion_rate = Column(Float)              # 完播率（视频）

    # 原始数据备份（各平台返回的 JSON）
    raw_data = Column(JSONB)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("idx_analytics_platform_date", "platform", "stat_date"),
        Index("idx_analytics_content_id", "content_id"),
        # 同平台同内容同日期唯一（upsert 用）
        Index("idx_analytics_unique", "platform", "content_id", "stat_date", unique=True),
    )


# ─────────────────────────────────────────────────────────
# LLM 用量日志表（用于成本分析）
# ─────────────────────────────────────────────────────────
class LLMUsageLog(Base):
    __tablename__ = "llm_usage_logs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    content_id = Column(UUID(as_uuid=False), ForeignKey("contents.id"), nullable=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(100), nullable=False)
    operation = Column(String(50))                       # generate/revise/trending
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    cost_cny = Column(Float, default=0.0)
    latency_ms = Column(Integer)                         # 耗时毫秒
    success = Column(Boolean, default=True)
    error_message = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("idx_llm_logs_provider", "provider"),
        Index("idx_llm_logs_created_at", "created_at"),
    )
