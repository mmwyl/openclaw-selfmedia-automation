"""
数据分析服务 — 完整实现
从 analytics 表聚合数据，支持周/月环比计算
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import Analytics, Content
from app.schemas.content import AnalyticsItem, AnalyticsResponse, SearchCommentsRequest

logger = logging.getLogger(__name__)


def _period_to_dates(period: str) -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    if period == "last_week":
        end = now
        start = now - timedelta(days=7)
    elif period == "last_month":
        end = now
        start = now - timedelta(days=30)
    elif period == "last_quarter":
        end = now
        start = now - timedelta(days=90)
    else:
        end = now
        start = now - timedelta(days=7)
    return start, end


class AnalyticsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── 汇总数据 ──────────────────────────────────────────
    async def get_summary(self, period: str = "last_week") -> AnalyticsResponse:
        start, end = _period_to_dates(period)
        # 上一个同等周期（用于环比）
        delta = end - start
        prev_start, prev_end = start - delta, start

        # 当期各平台聚合
        curr_rows = await self._agg_by_platform(start, end)
        prev_rows = await self._agg_by_platform(prev_start, prev_end)
        prev_map = {r["platform"]: r for r in prev_rows}

        items: List[AnalyticsItem] = []
        total_views = total_plays = total_followers = 0

        for r in curr_rows:
            prev = prev_map.get(r["platform"], {})
            prev_views = prev.get("views", 0) or 0
            change_pct = None
            if prev_views > 0:
                change_pct = round((r["views"] - prev_views) / prev_views * 100, 1)

            items.append(AnalyticsItem(
                platform=r["platform"],
                views=r["views"],
                plays=r["plays"],
                likes=r["likes"],
                comments=r["comments"],
                shares=r["shares"],
                favorites=r["favorites"],
                followers_gained=r["followers_gained"],
                change_pct=change_pct,
            ))
            total_views += r["views"]
            total_plays += r["plays"]
            total_followers += r["followers_gained"]

        top = await self.get_top_content(period, limit=5)

        return AnalyticsResponse(
            period=period,
            generated_at=datetime.now(timezone.utc),
            summary={
                "total_views": total_views,
                "total_plays": total_plays,
                "total_followers_gained": total_followers,
                "platforms_count": len(items),
            },
            by_platform=items,
            top_content=top.get("top_content", []),
        )

    # ── 最热内容排行 ──────────────────────────────────────
    async def get_top_content(self, period: str = "last_week", limit: int = 10) -> dict:
        start, end = _period_to_dates(period)

        result = await self.db.execute(
            select(
                Analytics.content_id,
                Content.title,
                Content.content_type,
                func.sum(Analytics.views + Analytics.plays).label("total_reach"),
                func.sum(Analytics.likes + Analytics.comments + Analytics.favorites).label("engagement"),
            )
            .join(Content, Analytics.content_id == Content.id, isouter=True)
            .where(Analytics.stat_date >= start, Analytics.stat_date <= end)
            .where(Analytics.content_id.isnot(None))
            .group_by(Analytics.content_id, Content.title, Content.content_type)
            .order_by(text("total_reach DESC"))
            .limit(limit)
        )
        rows = result.all()

        return {
            "period": period,
            "top_content": [
                {
                    "content_id": str(r.content_id),
                    "title": r.title or "（未知内容）",
                    "content_type": r.content_type,
                    "total_reach": r.total_reach or 0,
                    "engagement": r.engagement or 0,
                }
                for r in rows
            ],
        }

    # ── 评论分析（调用 MediaCrawler 数据）────────────────
    async def analyze_comments(self, request: SearchCommentsRequest) -> dict:
        """
        从 analytics raw_data 字段提取评论关键词。
        MediaCrawler 采集时会把评论词云写入 raw_data.top_comments_keywords。
        """
        start, end = _period_to_dates(request.date_range)

        conditions = [
            Analytics.stat_date >= start,
            Analytics.stat_date <= end,
        ]
        if request.platforms:
            conditions.append(Analytics.platform.in_([p.value for p in request.platforms]))

        result = await self.db.execute(
            select(Analytics.platform, Analytics.raw_data)
            .where(*conditions)
            .where(Analytics.raw_data.isnot(None))
            .limit(request.limit)
        )
        rows = result.all()

        # 聚合各平台 raw_data 里的关键词
        keyword_freq: dict[str, int] = {}
        platform_insights: dict[str, list] = {}

        for row in rows:
            if not row.raw_data:
                continue
            keywords = row.raw_data.get("top_comments_keywords", [])
            for kw in keywords:
                word = kw.get("word", "")
                freq = kw.get("count", 1)
                if word:
                    keyword_freq[word] = keyword_freq.get(word, 0) + freq

            top_comments = row.raw_data.get("top_comments", [])
            if top_comments:
                platform_insights.setdefault(row.platform, []).extend(top_comments[:3])

        sorted_keywords = sorted(keyword_freq.items(), key=lambda x: -x[1])

        return {
            "date_range": request.date_range,
            "keywords": [{"word": w, "count": c} for w, c in sorted_keywords[:50]],
            "platform_insights": platform_insights,
            "total_records_analyzed": len(rows),
        }

    # ── 写入采集数据（MediaCrawler 回调时调用）───────────
    async def upsert_analytics(
        self,
        platform: str,
        stat_date: datetime,
        views: int = 0,
        plays: int = 0,
        likes: int = 0,
        comments: int = 0,
        shares: int = 0,
        favorites: int = 0,
        followers_gained: int = 0,
        content_id: Optional[str] = None,
        raw_data: Optional[dict] = None,
    ) -> None:
        """Upsert 一条运营数据记录（同平台同内容同日期唯一）"""
        existing = await self.db.execute(
            select(Analytics).where(
                Analytics.platform == platform,
                Analytics.stat_date == stat_date,
                Analytics.content_id == content_id,
            )
        )
        row = existing.scalar_one_or_none()

        if row:
            row.views = views
            row.plays = plays
            row.likes = likes
            row.comments = comments
            row.shares = shares
            row.favorites = favorites
            row.followers_gained = followers_gained
            row.raw_data = raw_data
        else:
            self.db.add(Analytics(
                platform=platform,
                stat_date=stat_date,
                content_id=content_id,
                views=views, plays=plays, likes=likes,
                comments=comments, shares=shares,
                favorites=favorites, followers_gained=followers_gained,
                raw_data=raw_data,
            ))

        await self.db.commit()

    # ── 内部工具 ─────────────────────────────────────────
    async def _agg_by_platform(self, start: datetime, end: datetime) -> list:
        result = await self.db.execute(
            select(
                Analytics.platform,
                func.sum(Analytics.views).label("views"),
                func.sum(Analytics.plays).label("plays"),
                func.sum(Analytics.likes).label("likes"),
                func.sum(Analytics.comments).label("comments"),
                func.sum(Analytics.shares).label("shares"),
                func.sum(Analytics.favorites).label("favorites"),
                func.sum(Analytics.followers_gained).label("followers_gained"),
            )
            .where(Analytics.stat_date >= start, Analytics.stat_date <= end)
            .group_by(Analytics.platform)
        )
        return [
            {
                "platform": r.platform,
                "views": r.views or 0,
                "plays": r.plays or 0,
                "likes": r.likes or 0,
                "comments": r.comments or 0,
                "shares": r.shares or 0,
                "favorites": r.favorites or 0,
                "followers_gained": r.followers_gained or 0,
            }
            for r in result.all()
        ]
