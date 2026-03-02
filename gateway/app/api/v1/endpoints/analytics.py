"""
数据分析端点
GET  /api/v1/analytics/summary         - 平台汇总数据
GET  /api/v1/analytics/top-content     - 最热内容排行
POST /api/v1/analytics/comments        - 用户评论分析
POST /api/v1/analytics/ingest          - MediaCrawler 数据写入（内部接口）
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.content import AnalyticsResponse, SearchCommentsRequest
from app.services.analytics_service import AnalyticsService

router = APIRouter()


@router.get("/summary", response_model=AnalyticsResponse, summary="获取运营数据汇总")
async def get_summary(
    period: str = Query("last_week", description="last_week / last_month / last_quarter"),
    db: AsyncSession = Depends(get_db),
):
    service = AnalyticsService(db)
    return await service.get_summary(period)


@router.get("/top-content", summary="最热内容排行")
async def get_top_content(
    period: str = Query("last_week"),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    service = AnalyticsService(db)
    return await service.get_top_content(period, limit)


@router.post("/comments", summary="用户评论分析")
async def analyze_comments(request: SearchCommentsRequest, db: AsyncSession = Depends(get_db)):
    service = AnalyticsService(db)
    return await service.analyze_comments(request)


class IngestPayload(BaseModel):
    platform: str
    stat_date: datetime
    views: int = 0
    plays: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    favorites: int = 0
    followers_gained: int = 0
    content_id: Optional[str] = None
    raw_data: Optional[dict] = None


@router.post("/ingest", summary="写入采集数据（MediaCrawler 内部调用）")
async def ingest_analytics(payload: IngestPayload, db: AsyncSession = Depends(get_db)):
    service = AnalyticsService(db)
    await service.upsert_analytics(**payload.model_dump())
    return {"status": "ok"}
