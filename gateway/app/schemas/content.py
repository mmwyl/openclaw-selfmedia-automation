"""
内容相关的 Pydantic Schema 定义
"""
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl


class ContentType(str, Enum):
    ARTICLE = "article"             # 图文文章
    VIDEO_SCRIPT = "video_script"   # 视频脚本
    XHS_POST = "xhs_post"           # 小红书图文
    SHORT_VIDEO = "short_video"     # 短视频


class Platform(str, Enum):
    # 图文平台
    WECHAT = "wechat"
    ZHIHU = "zhihu"
    BAIJIAHAO = "baijiahao"
    TOUTIAO = "toutiao"
    SOHU = "sohu"
    WANGYI = "wangyi"
    PENGUIN = "penguin"
    CSDN = "csdn"
    # 视频平台
    DOUYIN = "douyin"
    SHIPIN_HAO = "shipinhao"
    BILIBILI = "bilibili"
    XIAOHONGSHU = "xiaohongshu"
    KUAISHOU = "kuaishou"
    # 组合
    ALL_GRAPHIC = "all_graphic"     # 全部图文平台
    ALL_VIDEO = "all_video"         # 全部视频平台
    ALL = "all"                     # 全部平台


class BrandTone(str, Enum):
    PROFESSIONAL = "professional"   # 专业严谨
    FRIENDLY = "friendly"           # 亲切友好
    MARKETING = "marketing"         # 营销种草
    TECHNICAL = "technical"         # 技术干货
    STORYTELLING = "storytelling"   # 故事叙述


# ── 请求 Schema ────────────────────────────────────────

class CreateContentRequest(BaseModel):
    topic: str = Field(..., description="内容主题或标题", min_length=2, max_length=200)
    content_type: ContentType = Field(ContentType.ARTICLE, description="内容类型")
    target_platforms: List[Platform] = Field(
        default=[Platform.WECHAT], description="目标发布平台"
    )
    brand_tone: BrandTone = Field(BrandTone.PROFESSIONAL, description="品牌语气")
    keywords: Optional[List[str]] = Field(None, description="重点关键词")
    reference_url: Optional[str] = Field(None, description="参考文章 URL")
    attachments: Optional[List[str]] = Field(None, description="附件 URL 列表（图片/视频）")
    word_count: Optional[int] = Field(None, ge=300, le=5000, description="目标字数（文章）")
    duration_seconds: Optional[int] = Field(None, ge=15, le=600, description="目标时长（视频脚本）")
    extra_instructions: Optional[str] = Field(None, description="额外创作指令")


class PublishContentRequest(BaseModel):
    content_id: str = Field(..., description="内容 ID")
    platforms: List[Platform] = Field(..., description="发布平台")
    schedule_time: Optional[datetime] = Field(None, description="定时发布时间，为空则立即发布")
    cover_image_url: Optional[str] = Field(None, description="自定义封面图 URL")
    tags: Optional[List[str]] = Field(None, description="标签")
    location: Optional[str] = Field(None, description="发布地点（小红书等平台）")


class GetAnalyticsRequest(BaseModel):
    platforms: Optional[List[Platform]] = Field(None, description="平台筛选，为空则查全部")
    period: str = Field("last_week", description="时间范围：last_week/last_month/last_30days")
    metrics: Optional[List[str]] = Field(
        None, description="指标筛选：views/plays/likes/comments/shares/favorites"
    )
    content_id: Optional[str] = Field(None, description="指定内容 ID，为空则查汇总")


class GetTrendingRequest(BaseModel):
    category: Optional[str] = Field(None, description="内容分类/行业")
    platform: Optional[Platform] = Field(None, description="平台筛选")
    count: int = Field(10, ge=1, le=50, description="返回数量")


class GenerateReportRequest(BaseModel):
    period: str = Field("last_week", description="报告周期")
    include_platforms: Optional[List[Platform]] = Field(None, description="包含平台")
    include_competitor: bool = Field(False, description="是否包含竞品分析")
    format: str = Field("feishu_card", description="输出格式：feishu_card/markdown/pdf")


class SearchCommentsRequest(BaseModel):
    keywords: Optional[List[str]] = Field(None, description="关键词筛选")
    platforms: Optional[List[Platform]] = Field(None, description="平台筛选")
    date_range: str = Field("last_week", description="时间范围")
    sentiment: Optional[str] = Field(None, description="情感筛选：positive/negative/neutral")
    limit: int = Field(100, ge=1, le=1000)


# ── 响应 Schema ────────────────────────────────────────

class ContentResponse(BaseModel):
    content_id: str
    title: str
    content_type: ContentType
    status: str                    # draft / ready / published / failed
    preview_url: Optional[str]
    word_count: Optional[int]
    created_at: datetime
    platforms_status: Optional[Dict[str, str]] = None
    ai_summary: Optional[str] = None


class AnalyticsItem(BaseModel):
    platform: str
    views: int = 0
    plays: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    favorites: int = 0
    followers_gained: int = 0
    change_pct: Optional[float] = None   # 环比变化百分比


class AnalyticsResponse(BaseModel):
    period: str
    generated_at: datetime
    summary: Dict[str, Any]
    by_platform: List[AnalyticsItem]
    top_content: Optional[List[Dict[str, Any]]] = None
    user_insights: Optional[Dict[str, Any]] = None


class TrendingTopic(BaseModel):
    title: str
    heat_score: float
    platform: str
    category: str
    reason: str                    # 推荐理由
    suggested_angle: Optional[str] = None


class TrendingResponse(BaseModel):
    topics: List[TrendingTopic]
    generated_at: datetime
