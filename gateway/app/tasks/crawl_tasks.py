"""数据采集相关 Celery 任务"""
import asyncio
import logging
import httpx
from app.celery_app import celery_app
from app.core.config import settings

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.crawl_tasks.crawl_all_platforms")
def crawl_all_platforms():
    """触发 MediaCrawler 采集所有平台上周数据"""
    async def _run():
        platforms = settings.CRAWLER_PLATFORMS.split(",") if hasattr(settings, "CRAWLER_PLATFORMS") else \
            ["xhs", "douyin", "bilibili", "weibo", "zhihu", "kuaishou"]
        async with httpx.AsyncClient(base_url=settings.MEDIACRAWLER_BASE_URL, timeout=30.0) as client:
            for platform in platforms:
                try:
                    resp = await client.post(
                        "/api/crawl",
                        json={"platform": platform.strip(), "period": "last_week"},
                    )
                    logger.info(f"触发 {platform} 采集: {resp.status_code}")
                except Exception as e:
                    logger.error(f"触发 {platform} 采集失败: {e}")
    asyncio.run(_run())
