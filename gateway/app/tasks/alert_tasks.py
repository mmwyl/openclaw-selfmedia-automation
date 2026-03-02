"""告警相关 Celery 任务"""
import asyncio
from app.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.alert import check_analytics_drop


@celery_app.task(name="app.tasks.alert_tasks.check_data_anomaly")
def check_data_anomaly():
    """每天 10:00 检查数据异常并告警"""
    asyncio.run(check_analytics_drop(AsyncSessionLocal))
