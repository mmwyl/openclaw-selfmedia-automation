"""
热点选题端点
GET /api/v1/trending/topics - 获取热点选题推荐
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.content import TrendingResponse
from app.services.trending_service import TrendingService

router = APIRouter()


@router.get(
    "/topics",
    response_model=TrendingResponse,
    summary="获取热点选题推荐",
    description="""
基于多平台热搜数据 + 历史内容表现，推荐当前最适合创作的选题。

每个选题包含：
- 热度评分
- 推荐创作角度
- 参考标题建议
- 推荐原因（数据支撑）
    """,
)
async def get_trending_topics(
    category: str = Query(None, description="内容分类"),
    count: int = Query(10, ge=1, le=30),
    db: AsyncSession = Depends(get_db),
):
    service = TrendingService(db)
    return await service.get_recommendations(category=category, count=count)
