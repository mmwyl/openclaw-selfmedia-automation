"""
内容发布端点
POST /api/v1/publish/             - 发布内容
GET  /api/v1/publish/{task_id}    - 查询单条任务状态
GET  /api/v1/publish/content/{content_id} - 查询内容所有平台发布状态
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.content import Platform, PublishContentRequest
from app.services.publish_service import (
    AITOEARN_PLATFORMS, LONGTAIL_PLATFORMS, PublishService,
)

router = APIRouter()

PLATFORM_GROUPS = {
    Platform.ALL_GRAPHIC: [
        Platform.WECHAT, Platform.ZHIHU, Platform.BAIJIAHAO,
        Platform.TOUTIAO, Platform.SOHU, Platform.WANGYI,
        Platform.PENGUIN, Platform.CSDN,
    ],
    Platform.ALL_VIDEO: [
        Platform.DOUYIN, Platform.SHIPIN_HAO, Platform.BILIBILI,
        Platform.XIAOHONGSHU, Platform.KUAISHOU,
    ],
}


@router.post("/", summary="发布内容到指定平台")
async def publish_content(
    request: PublishContentRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    service = PublishService(db)
    platforms = _expand_platforms(request.platforms)
    batch_id = await service.create_publish_task(request.content_id, platforms, request)

    # 每个任务异步独立执行
    for platform in platforms:
        # 通过 batch_id 找 task_id 再执行（此处简化：后续由 celery worker 接管）
        background_tasks.add_task(_trigger_platform, service, request.content_id, platform, request)

    return {
        "batch_id": batch_id,
        "status": "queued",
        "platforms": [p.value for p in platforms],
        "schedule_time": request.schedule_time,
        "message": f"已创建 {len(platforms)} 个发布任务",
    }


@router.get("/{task_id}", summary="查询发布任务状态")
async def get_publish_status(task_id: str, db: AsyncSession = Depends(get_db)):
    service = PublishService(db)
    result = await service.get_task_status(task_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"任务 {task_id} 不存在")
    return result


@router.get("/content/{content_id}", summary="查询内容所有平台发布状态")
async def get_content_publish_status(content_id: str, db: AsyncSession = Depends(get_db)):
    service = PublishService(db)
    tasks = await service.get_tasks_by_content(content_id)
    return {"content_id": content_id, "tasks": tasks, "total": len(tasks)}


def _expand_platforms(platforms: list) -> list:
    expanded = []
    for p in platforms:
        if p == Platform.ALL:
            expanded.extend(PLATFORM_GROUPS[Platform.ALL_GRAPHIC])
            expanded.extend(PLATFORM_GROUPS[Platform.ALL_VIDEO])
        elif p in PLATFORM_GROUPS:
            expanded.extend(PLATFORM_GROUPS[p])
        else:
            expanded.append(p)
    seen = set()
    return [x for x in expanded if not (x in seen or seen.add(x))]


async def _trigger_platform(service, content_id, platform, request):
    """为单个平台找到 pending task 并执行"""
    from sqlalchemy import select
    from app.models.content import PublishTask
    result = await service.db.execute(
        select(PublishTask).where(
            PublishTask.content_id == content_id,
            PublishTask.platform == platform.value,
            PublishTask.status.in_(["pending", "scheduled"]),
        ).order_by(PublishTask.created_at.desc()).limit(1)
    )
    task = result.scalar_one_or_none()
    if task:
        await service.execute_publish(task.id)
