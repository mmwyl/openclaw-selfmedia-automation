"""
内容发布服务 — 完整实现
任务入库 → 调 AiToEarn API → 状态轮询 → 结果回写
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.content import Content, PublishTask
from app.schemas.content import Platform, PublishContentRequest

logger = logging.getLogger(__name__)

# 平台路由：由 AiToEarn 处理（图文 + 视频统一）
AITOEARN_PLATFORMS = {
    Platform.WECHAT, Platform.ZHIHU, Platform.BAIJIAHAO, Platform.TOUTIAO,
    Platform.DOUYIN, Platform.SHIPIN_HAO, Platform.BILIBILI,
    Platform.XIAOHONGSHU, Platform.KUAISHOU,
}

# 长尾平台：Wechatsync 半自动（需人工在浏览器插件确认）
LONGTAIL_PLATFORMS = {
    Platform.SOHU, Platform.WANGYI, Platform.PENGUIN, Platform.CSDN,
}


class PublishService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── 创建发布任务 ──────────────────────────────────────
    async def create_publish_task(
        self,
        content_id: str,
        platforms: List[Platform],
        request: PublishContentRequest,
    ) -> str:
        """为每个目标平台创建一条发布任务记录，返回 batch task_id"""
        batch_id = str(uuid.uuid4())

        for platform in platforms:
            task = PublishTask(
                id=str(uuid.uuid4()),
                content_id=content_id,
                platform=platform.value,
                status="scheduled" if request.schedule_time else "pending",
                schedule_time=request.schedule_time,
                cover_image_url=request.cover_image_url,
                tags=request.tags or [],
                location=request.location,
            )
            self.db.add(task)

        await self.db.commit()
        logger.info(f"批次 {batch_id}：为内容 {content_id} 创建 {len(platforms)} 条发布任务")
        return batch_id

    # ── 执行发布 ──────────────────────────────────────────
    async def execute_publish(self, task_id: str) -> None:
        """执行单条发布任务"""
        result = await self.db.execute(
            select(PublishTask).where(PublishTask.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            logger.error(f"任务 {task_id} 不存在")
            return

        # 取内容正文
        content_result = await self.db.execute(
            select(Content).where(Content.id == task.content_id)
        )
        content = content_result.scalar_one_or_none()
        if not content or content.status != "ready":
            await self._mark_task(task_id, "failed", error="内容尚未就绪或不存在")
            return

        platform = Platform(task.platform)

        if platform in AITOEARN_PLATFORMS:
            await self._publish_via_aitoearn(task, content)
        elif platform in LONGTAIL_PLATFORMS:
            await self._mark_task(
                task_id, "pending_manual",
                error=None,
                extra={"message": f"请在 Wechatsync 插件中手动发布到 {task.platform}"},
            )
        else:
            await self._mark_task(task_id, "failed", error=f"不支持的平台: {task.platform}")

    async def execute_pending_tasks(self) -> None:
        """批量执行所有 pending 任务（由 Celery beat 定时调用）"""
        result = await self.db.execute(
            select(PublishTask).where(PublishTask.status == "pending")
        )
        tasks = result.scalars().all()
        for task in tasks:
            try:
                await self.execute_publish(task.id)
            except Exception as e:
                logger.error(f"执行任务 {task.id} 异常: {e}")

    # ── 查询状态 ──────────────────────────────────────────
    async def get_task_status(self, task_id: str) -> Optional[dict]:
        result = await self.db.execute(
            select(PublishTask).where(PublishTask.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            return None
        return {
            "task_id": task.id,
            "content_id": task.content_id,
            "platform": task.platform,
            "status": task.status,
            "platform_post_url": task.platform_post_url,
            "error_message": task.error_message,
            "published_at": task.published_at.isoformat() if task.published_at else None,
            "created_at": task.created_at.isoformat() if task.created_at else None,
        }

    async def get_tasks_by_content(self, content_id: str) -> List[dict]:
        result = await self.db.execute(
            select(PublishTask).where(PublishTask.content_id == content_id)
        )
        tasks = result.scalars().all()
        return [
            {
                "task_id": t.id,
                "platform": t.platform,
                "status": t.status,
                "platform_post_url": t.platform_post_url,
                "published_at": t.published_at.isoformat() if t.published_at else None,
            }
            for t in tasks
        ]

    # ── AiToEarn 发布（核心）─────────────────────────────
    async def _publish_via_aitoearn(self, task: PublishTask, content: Content) -> None:
        async with httpx.AsyncClient(
            base_url=settings.AITOEARN_BASE_URL,
            headers={"Authorization": f"Bearer {settings.AITOEARN_API_KEY}"},
            timeout=60.0,
        ) as client:
            try:
                await self._mark_task(task.id, "publishing")

                payload = {
                    "platform": task.platform,
                    "title": content.title,
                    "content": content.body,
                    "content_type": content.content_type,
                    "cover_image_url": task.cover_image_url,
                    "tags": task.tags or [],
                    "location": task.location,
                    "schedule_time": task.schedule_time.isoformat() if task.schedule_time else None,
                }

                resp = await client.post("/api/v1/publish", json=payload)
                resp.raise_for_status()
                data = resp.json()

                await self._mark_task(
                    task.id, "success",
                    platform_post_id=data.get("post_id"),
                    platform_post_url=data.get("post_url"),
                    aitoearn_task_id=data.get("task_id"),
                )
                logger.info(f"任务 {task.id} 发布成功 → {task.platform}: {data.get('post_url')}")

            except httpx.HTTPStatusError as e:
                error_msg = f"AiToEarn API 错误 {e.response.status_code}: {e.response.text[:300]}"
                logger.error(f"任务 {task.id} 发布失败: {error_msg}")
                retry = task.retry_count + 1
                if retry < settings.PUBLISH_RETRY_MAX:
                    await self._mark_task(task.id, "pending", error=error_msg, retry=retry)
                else:
                    await self._mark_task(task.id, "failed", error=error_msg)

            except Exception as e:
                logger.error(f"任务 {task.id} 发布异常: {e}")
                await self._mark_task(task.id, "failed", error=str(e))

    async def _mark_task(
        self,
        task_id: str,
        status: str,
        error: Optional[str] = None,
        platform_post_id: Optional[str] = None,
        platform_post_url: Optional[str] = None,
        aitoearn_task_id: Optional[str] = None,
        retry: Optional[int] = None,
        extra: Optional[dict] = None,
    ) -> None:
        values: dict = {"status": status, "updated_at": datetime.now(timezone.utc)}
        if error is not None:
            values["error_message"] = error
        if platform_post_id:
            values["platform_post_id"] = platform_post_id
        if platform_post_url:
            values["platform_post_url"] = platform_post_url
        if aitoearn_task_id:
            values["aitoearn_task_id"] = aitoearn_task_id
        if retry is not None:
            values["retry_count"] = retry
        if status == "success":
            values["published_at"] = datetime.now(timezone.utc)
        await self.db.execute(
            update(PublishTask).where(PublishTask.id == task_id).values(**values)
        )
        await self.db.commit()
