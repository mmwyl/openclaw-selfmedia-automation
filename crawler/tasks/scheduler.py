"""
MediaCrawler 任务调度器 — 完整实现
调用 MediaCrawler HTTP API 采集各平台数据，并写回 Gateway Analytics
"""
import asyncio
import logging
import os
from datetime import datetime, timezone

import httpx
from celery import Celery
from celery.schedules import crontab

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BROKER_URL      = os.getenv("CELERY_BROKER_URL", "redis://:password@redis:6379/1")
CRAWLER_URL     = os.getenv("MEDIACRAWLER_BASE_URL", "http://mediacrawler:8080")
GATEWAY_URL     = os.getenv("GATEWAY_URL", "http://gateway:8000")
PLATFORMS       = os.getenv("CRAWLER_PLATFORMS", "xhs,douyin,bilibili,weibo,zhihu,kuaishou").split(",")
CRAWLER_TOKEN   = os.getenv("MEDIACRAWLER_TOKEN", "")

app = Celery("crawler", broker=BROKER_URL)
app.conf.update(
    task_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
)
app.conf.beat_schedule = {
    # 每周一 02:00 采集上周数据
    "weekly-crawl": {
        "task": "tasks.scheduler.run_weekly_crawl",
        "schedule": crontab(hour=2, minute=0, day_of_week=1),
    },
    # 每天 08:00 采集昨天数据（增量更新）
    "daily-crawl": {
        "task": "tasks.scheduler.run_daily_crawl",
        "schedule": crontab(hour=8, minute=0),
    },
}


@app.task(bind=True, max_retries=3, default_retry_delay=300)
def run_weekly_crawl(self):
    """每周全量采集"""
    logger.info("▶ 开始每周全量数据采集...")
    try:
        asyncio.run(_crawl_all("last_week"))
        logger.info("✅ 每周采集完成")
    except Exception as e:
        logger.error(f"每周采集失败: {e}")
        raise self.retry(exc=e)


@app.task(bind=True, max_retries=3, default_retry_delay=60)
def run_daily_crawl(self):
    """每日增量采集"""
    logger.info("▶ 开始每日增量数据采集...")
    try:
        asyncio.run(_crawl_all("yesterday"))
        logger.info("✅ 每日采集完成")
    except Exception as e:
        logger.error(f"每日采集失败: {e}")
        raise self.retry(exc=e)


@app.task
def crawl_platform(platform: str, period: str = "yesterday"):
    """单平台按需采集"""
    asyncio.run(_crawl_single(platform, period))


async def _crawl_all(period: str):
    tasks = [_crawl_single(p.strip(), period) for p in PLATFORMS if p.strip()]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for platform, result in zip(PLATFORMS, results):
        if isinstance(result, Exception):
            logger.error(f"  ✗ {platform}: {result}")
        else:
            logger.info(f"  ✓ {platform}: {result}")


async def _crawl_single(platform: str, period: str) -> str:
    """调用 MediaCrawler 采集单平台，将结果写入 Gateway"""
    headers = {}
    if CRAWLER_TOKEN:
        headers["Authorization"] = f"Bearer {CRAWLER_TOKEN}"

    async with httpx.AsyncClient(timeout=120.0) as client:
        # 1. 触发 MediaCrawler 采集
        try:
            crawl_resp = await client.post(
                f"{CRAWLER_URL}/api/crawl",
                json={"platform": platform, "period": period},
                headers=headers,
            )
            crawl_resp.raise_for_status()
            crawl_data = crawl_resp.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                # MediaCrawler 可能不支持此接口，尝试旧接口
                crawl_resp = await client.post(
                    f"{CRAWLER_URL}/crawl",
                    json={"platform": platform, "type": period},
                    headers=headers,
                )
                crawl_resp.raise_for_status()
                crawl_data = crawl_resp.json()
            else:
                raise

        # 2. 解析采集结果并写入 Gateway Analytics
        records = crawl_data.get("records", [])
        if not records:
            return f"无数据（{period}）"

        stat_date = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        written = 0

        async with httpx.AsyncClient(base_url=GATEWAY_URL, timeout=10.0) as gw:
            for record in records:
                try:
                    await gw.post("/api/v1/analytics/ingest", json={
                        "platform": platform,
                        "stat_date": stat_date.isoformat(),
                        "views": record.get("views", record.get("read_count", 0)),
                        "plays": record.get("plays", record.get("play_count", 0)),
                        "likes": record.get("likes", record.get("liked_count", 0)),
                        "comments": record.get("comments", record.get("comment_count", 0)),
                        "shares": record.get("shares", record.get("share_count", 0)),
                        "favorites": record.get("favorites", record.get("collected_count", 0)),
                        "followers_gained": record.get("followers_gained", 0),
                        "content_id": record.get("content_id"),
                        "raw_data": record,
                    })
                    written += 1
                except Exception as e:
                    logger.warning(f"写入 {platform} 记录失败: {e}")

        return f"写入 {written}/{len(records)} 条记录"
