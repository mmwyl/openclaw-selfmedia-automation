"""发布相关 Celery 任务"""
import asyncio
from app.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.services.publish_service import PublishService


@celery_app.task(name="app.tasks.publish_tasks.execute_scheduled_tasks", bind=True, max_retries=3)
def execute_scheduled_tasks(self):
    """检查并执行到期的定时发布任务"""
    async def _run():
        async with AsyncSessionLocal() as db:
            service = PublishService(db)
            await service.execute_pending_tasks()
    asyncio.run(_run())
