"""报告相关 Celery 任务"""
import asyncio
from app.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.schemas.content import GenerateReportRequest
from app.services.report_service import ReportService


@celery_app.task(name="app.tasks.report_tasks.send_weekly_report")
def send_weekly_report():
    """每周一自动生成并推送周报"""
    async def _run():
        async with AsyncSessionLocal() as db:
            service = ReportService(db)
            report_id = await service.create_report(
                GenerateReportRequest(period="last_week", format="feishu_card")
            )
            await service.generate(report_id, GenerateReportRequest(period="last_week", format="feishu_card"))
            await service.push_to_bot(report_id, target="both")
    asyncio.run(_run())
