"""
运营报告端点
POST /api/v1/reports/generate  - 生成报告
POST /api/v1/reports/push      - 推送报告到飞书/钉钉
"""
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.content import GenerateReportRequest
from app.services.report_service import ReportService

router = APIRouter()


@router.post(
    "/generate",
    summary="生成运营报告",
    description="生成周报/月报，支持输出为飞书卡片、Markdown、PDF 格式",
)
async def generate_report(
    request: GenerateReportRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    service = ReportService(db)
    report_id = await service.create_report(request)
    background_tasks.add_task(service.generate, report_id, request)
    return {"report_id": report_id, "status": "generating"}


@router.post(
    "/push",
    summary="推送报告到 Bot",
    description="将已生成的报告推送到飞书群/钉钉群",
)
async def push_report(
    report_id: str,
    target: str = "feishu",  # feishu | dingtalk | both
    db: AsyncSession = Depends(get_db),
):
    service = ReportService(db)
    result = await service.push_to_bot(report_id, target)
    return result
