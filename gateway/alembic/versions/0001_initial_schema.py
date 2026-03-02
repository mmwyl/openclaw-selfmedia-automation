"""初始数据库 Schema

Revision ID: 0001
Revises: 
Create Date: 2026-03-01
"""
from typing import Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("content_type", sa.String(50), nullable=False),
        sa.Column("body", sa.Text()),
        sa.Column("cover_image_url", sa.String(2000)),
        sa.Column("status", sa.String(20), default="generating"),
        sa.Column("word_count", sa.Integer()),
        sa.Column("topic", sa.String(500)),
        sa.Column("keywords", postgresql.JSONB(), default=list),
        sa.Column("target_platforms", postgresql.JSONB(), default=list),
        sa.Column("brand_tone", sa.String(50)),
        sa.Column("extra_instructions", sa.Text()),
        sa.Column("llm_provider", sa.String(50)),
        sa.Column("llm_model", sa.String(100)),
        sa.Column("llm_input_tokens", sa.Integer(), default=0),
        sa.Column("llm_output_tokens", sa.Integer(), default=0),
        sa.Column("llm_cost_cny", sa.Float(), default=0.0),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_contents_status", "contents", ["status"])
    op.create_index("idx_contents_created_at", "contents", ["created_at"])
    op.create_index("idx_contents_content_type", "contents", ["content_type"])

    op.create_table(
        "publish_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("content_id", sa.String(36), sa.ForeignKey("contents.id"), nullable=False),
        sa.Column("platform", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), default="pending"),
        sa.Column("schedule_time", sa.DateTime(timezone=True)),
        sa.Column("cover_image_url", sa.String(2000)),
        sa.Column("tags", postgresql.JSONB(), default=list),
        sa.Column("location", sa.String(200)),
        sa.Column("platform_post_id", sa.String(200)),
        sa.Column("platform_post_url", sa.String(2000)),
        sa.Column("aitoearn_task_id", sa.String(200)),
        sa.Column("error_message", sa.Text()),
        sa.Column("retry_count", sa.Integer(), default=0),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_publish_tasks_content_id", "publish_tasks", ["content_id"])
    op.create_index("idx_publish_tasks_status", "publish_tasks", ["status"])
    op.create_index("idx_publish_tasks_platform", "publish_tasks", ["platform"])
    op.create_index("idx_publish_tasks_schedule", "publish_tasks", ["schedule_time"])

    op.create_table(
        "analytics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("platform", sa.String(50), nullable=False),
        sa.Column("content_id", sa.String(36), sa.ForeignKey("contents.id"), nullable=True),
        sa.Column("stat_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("views", sa.BigInteger(), default=0),
        sa.Column("plays", sa.BigInteger(), default=0),
        sa.Column("likes", sa.Integer(), default=0),
        sa.Column("comments", sa.Integer(), default=0),
        sa.Column("shares", sa.Integer(), default=0),
        sa.Column("favorites", sa.Integer(), default=0),
        sa.Column("followers_gained", sa.Integer(), default=0),
        sa.Column("completion_rate", sa.Float()),
        sa.Column("raw_data", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_analytics_platform_date", "analytics", ["platform", "stat_date"])
    op.create_index("idx_analytics_content_id", "analytics", ["content_id"])
    op.create_unique_constraint(
        "uq_analytics_platform_content_date",
        "analytics", ["platform", "content_id", "stat_date"]
    )

    op.create_table(
        "llm_usage_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("content_id", sa.String(36), sa.ForeignKey("contents.id"), nullable=True),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("operation", sa.String(50)),
        sa.Column("input_tokens", sa.Integer(), default=0),
        sa.Column("output_tokens", sa.Integer(), default=0),
        sa.Column("cost_cny", sa.Float(), default=0.0),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("success", sa.Boolean(), default=True),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_llm_logs_provider", "llm_usage_logs", ["provider"])
    op.create_index("idx_llm_logs_created_at", "llm_usage_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("llm_usage_logs")
    op.drop_table("analytics")
    op.drop_table("publish_tasks")
    op.drop_table("contents")
