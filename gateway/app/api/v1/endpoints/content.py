"""
内容生产端点
POST /api/v1/content/create          - 生成内容（异步）
GET  /api/v1/content/{id}            - 获取内容详情
GET  /api/v1/content/{id}/preview    - 获取预览链接
GET  /api/v1/content/{id}/render     - 渲染 HTML 预览页
PUT  /api/v1/content/{id}            - 修改内容
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.content import ContentResponse, ContentType, CreateContentRequest
from app.services.content_service import ContentService

router = APIRouter()


@router.post(
    "/create",
    response_model=ContentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="生成内容",
)
async def create_content(
    request: CreateContentRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    service = ContentService(db)
    content_id = str(uuid.uuid4())
    background_tasks.add_task(service.generate_content, content_id, request)
    return ContentResponse(
        content_id=content_id,
        title=request.topic,
        content_type=request.content_type,
        status="generating",
        preview_url=None,
        word_count=None,
        created_at=datetime.now(timezone.utc),
    )


@router.get("/{content_id}", response_model=ContentResponse, summary="获取内容详情")
async def get_content(content_id: str, db: AsyncSession = Depends(get_db)):
    service = ContentService(db)
    content = await service.get_content(content_id)
    if not content:
        raise HTTPException(status_code=404, detail=f"内容 {content_id} 不存在")
    return content


@router.get("/{content_id}/preview", summary="获取预览链接")
async def get_preview(content_id: str, db: AsyncSession = Depends(get_db)):
    service = ContentService(db)
    url = await service.get_preview_url(content_id)
    if not url:
        raise HTTPException(status_code=404, detail="内容尚未就绪，请稍后重试")
    return {"content_id": content_id, "preview_url": url}


@router.get("/{content_id}/render", response_class=HTMLResponse, summary="HTML 预览页")
async def render_content(content_id: str, db: AsyncSession = Depends(get_db)):
    service = ContentService(db)
    html = await service.render_content(content_id)
    if not html:
        raise HTTPException(status_code=404, detail="内容不存在或尚未生成")
    return HTMLResponse(content=html)


@router.put("/{content_id}", response_model=ContentResponse, summary="修改内容")
async def update_content(
    content_id: str,
    instruction: str,
    db: AsyncSession = Depends(get_db),
):
    service = ContentService(db)
    content = await service.revise_content(content_id, instruction)
    if not content:
        raise HTTPException(status_code=404, detail=f"内容 {content_id} 不存在或尚未就绪")
    return content
