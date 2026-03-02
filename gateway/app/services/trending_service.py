"""
热点选题服务 — 完整实现
数据来源优先级：
  1. AiToEarn Trend Radar API（如已配置）
  2. 本地 analytics 数据推断（历史爆款选题复用）
  3. LLM 结合当前热搜生成推荐
"""
import logging
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.llm.router import get_router
from app.models.content import Analytics, Content
from app.schemas.content import TrendingResponse, TrendingTopic

logger = logging.getLogger(__name__)


class TrendingService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_recommendations(
        self, category: Optional[str] = None, count: int = 10
    ) -> TrendingResponse:
        # 1. 先尝试 AiToEarn Trend Radar
        topics = await self._from_aitoearn(category, count)

        # 2. Fallback：从本地历史爆款推断
        if not topics:
            topics = await self._from_local_analytics(count)

        # 3. 再 Fallback：LLM 生成通用推荐
        if not topics:
            topics = await self._from_llm(category, count)

        return TrendingResponse(
            topics=topics[:count],
            generated_at=datetime.now(timezone.utc),
        )

    # ── 数据源 1：AiToEarn Trend Radar ────────────────────
    async def _from_aitoearn(
        self, category: Optional[str], count: int
    ) -> List[TrendingTopic]:
        if not settings.AITOEARN_BASE_URL or not settings.AITOEARN_API_KEY:
            return []
        try:
            async with httpx.AsyncClient(
                base_url=settings.AITOEARN_BASE_URL,
                headers={"Authorization": f"Bearer {settings.AITOEARN_API_KEY}"},
                timeout=15.0,
            ) as client:
                params = {"count": count}
                if category:
                    params["category"] = category
                resp = await client.get("/api/v1/trending", params=params)
                if resp.status_code != 200:
                    return []
                data = resp.json()
                topics = []
                for item in data.get("topics", []):
                    topics.append(TrendingTopic(
                        title=item.get("title", ""),
                        heat_score=float(item.get("heat_score", 0)),
                        platform=item.get("platform", "all"),
                        category=item.get("category", category or "general"),
                        reason=item.get("reason", "AiToEarn 热度榜上榜选题"),
                        suggested_angle=item.get("suggested_angle"),
                    ))
                logger.info(f"AiToEarn 返回 {len(topics)} 条热点")
                return topics
        except Exception as e:
            logger.warning(f"AiToEarn Trend Radar 不可用: {e}")
            return []

    # ── 数据源 2：本地历史爆款 ────────────────────────────
    async def _from_local_analytics(self, count: int) -> List[TrendingTopic]:
        try:
            # 查最近 30 天曝光最高的内容
            result = await self.db.execute(
                select(
                    Content.title,
                    Content.content_type,
                    Content.keywords,
                    func.sum(Analytics.views + Analytics.plays).label("total_reach"),
                    func.sum(Analytics.likes + Analytics.comments).label("engagement"),
                )
                .join(Analytics, Content.id == Analytics.content_id)
                .where(Content.title.isnot(None))
                .group_by(Content.id, Content.title, Content.content_type, Content.keywords)
                .order_by(desc("total_reach"))
                .limit(count * 2)
            )
            rows = result.all()
            if not rows:
                return []

            topics = []
            for row in rows[:count]:
                heat = min(100.0, float(row.total_reach or 0) / 1000)
                keywords = row.keywords or []
                kw_str = "、".join(keywords[:3]) if keywords else ""
                topics.append(TrendingTopic(
                    title=row.title,
                    heat_score=heat,
                    platform="all",
                    category=row.content_type or "article",
                    reason=f"历史爆款复用 — 总曝光 {row.total_reach:,}，互动 {row.engagement:,}",
                    suggested_angle=f"关键词：{kw_str}" if kw_str else None,
                ))
            logger.info(f"本地历史推断 {len(topics)} 条选题")
            return topics
        except Exception as e:
            logger.warning(f"本地历史分析失败: {e}")
            return []

    # ── 数据源 3：LLM 生成 ────────────────────────────────
    async def _from_llm(
        self, category: Optional[str], count: int
    ) -> List[TrendingTopic]:
        try:
            router = get_router()
            if not router.available_providers():
                return []

            brand = settings.BRAND_NAME or "科技自媒体"
            cat_str = f"，方向：{category}" if category else ""
            prompt = (
                f"你是资深自媒体运营专家，品牌：{brand}{cat_str}。\n"
                f"请给出 {count} 个当前适合创作的选题，以 JSON 数组返回，每项包含：\n"
                f'title（选题标题）, heat_score（0-100热度评分）, platform（推荐平台）, '
                f'category（内容分类）, reason（推荐理由，含数据依据）, suggested_angle（创作角度）\n'
                f"只返回 JSON 数组，不要任何说明文字。"
            )
            resp = await router.chat(
                messages=[{"role": "user", "content": prompt}],
                provider=router.available_providers()[0],
                model=None,  # 使用该 provider 默认第一个模型
                max_tokens=1500,
                temperature=0.7,
            )

            import json, re
            text = resp.content.strip()
            # 提取 JSON
            m = re.search(r"\[.*\]", text, re.DOTALL)
            if not m:
                return []
            items = json.loads(m.group(0))
            topics = []
            for item in items[:count]:
                topics.append(TrendingTopic(
                    title=item.get("title", ""),
                    heat_score=float(item.get("heat_score", 50)),
                    platform=item.get("platform", "all"),
                    category=item.get("category", "article"),
                    reason=item.get("reason", "AI 推荐"),
                    suggested_angle=item.get("suggested_angle"),
                ))
            logger.info(f"LLM 生成 {len(topics)} 条选题推荐")
            return topics
        except Exception as e:
            logger.warning(f"LLM 选题生成失败: {e}")
            return []
