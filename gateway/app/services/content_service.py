"""
内容生产服务 — 完整实现
生成 → 存库 → 查询 → 修改 → HTML 渲染 全流程
"""
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.llm.content_builder import generate_content as llm_generate
from app.core.llm.content_builder import revise_content as llm_revise
from app.models.content import Content, LLMUsageLog
from app.schemas.content import ContentResponse, ContentType, CreateContentRequest

logger = logging.getLogger(__name__)


class ContentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── 生成 ──────────────────────────────────────────────
    async def generate_content(self, content_id: str, request: CreateContentRequest) -> None:
        logger.info(f"开始生成内容 {content_id}，类型：{request.content_type.value}")
        start_ms = int(time.time() * 1000)

        # 先写 generating 记录
        row = Content(
            id=content_id,
            title=request.topic,
            content_type=request.content_type.value,
            topic=request.topic,
            keywords=request.keywords or [],
            target_platforms=[p.value for p in request.target_platforms],
            brand_tone=request.brand_tone.value,
            extra_instructions=request.extra_instructions,
            status="generating",
        )
        self.db.add(row)
        await self.db.commit()

        try:
            llm_resp = await llm_generate(
                topic=request.topic,
                content_type=request.content_type.value,
                brand_name=settings.BRAND_NAME,
                brand_tone=settings.BRAND_TONE,
                keywords=request.keywords or settings.brand_keywords,
                extra_instructions=request.extra_instructions or "",
                word_count=request.word_count or 1500,
                duration_seconds=request.duration_seconds or 60,
            )
            body = llm_resp.content
            await self.db.execute(
                update(Content).where(Content.id == content_id).values(
                    body=body,
                    word_count=len(body),
                    status="ready",
                    llm_provider=llm_resp.provider,
                    llm_model=llm_resp.model,
                    llm_input_tokens=llm_resp.usage.input_tokens,
                    llm_output_tokens=llm_resp.usage.output_tokens,
                    llm_cost_cny=llm_resp.usage.estimated_cost_cny,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            latency = int(time.time() * 1000) - start_ms
            self.db.add(LLMUsageLog(
                content_id=content_id,
                provider=llm_resp.provider,
                model=llm_resp.model,
                operation="generate",
                input_tokens=llm_resp.usage.input_tokens,
                output_tokens=llm_resp.usage.output_tokens,
                cost_cny=llm_resp.usage.estimated_cost_cny,
                latency_ms=latency,
                success=True,
            ))
            logger.info(
                f"内容 {content_id} 生成完成 | "
                f"{llm_resp.provider}/{llm_resp.model} | "
                f"tokens={llm_resp.usage.input_tokens}+{llm_resp.usage.output_tokens} | "
                f"耗时={latency}ms"
            )

        except Exception as e:
            logger.error(f"内容 {content_id} 生成失败: {e}")
            await self.db.execute(
                update(Content).where(Content.id == content_id).values(
                    status="failed", updated_at=datetime.now(timezone.utc)
                )
            )
            self.db.add(LLMUsageLog(
                content_id=content_id, provider="unknown", model="unknown",
                operation="generate", success=False, error_message=str(e),
                latency_ms=int(time.time() * 1000) - start_ms,
            ))

        await self.db.commit()

    # ── 查询 ──────────────────────────────────────────────
    async def get_content(self, content_id: str) -> Optional[ContentResponse]:
        result = await self.db.execute(select(Content).where(Content.id == content_id))
        row = result.scalar_one_or_none()
        return self._to_response(row) if row else None

    async def get_preview_url(self, content_id: str) -> Optional[str]:
        result = await self.db.execute(
            select(Content.status, Content.body).where(Content.id == content_id)
        )
        row = result.first()
        if not row or row.status not in ("ready", "published") or not row.body:
            return None
        return f"/api/v1/content/{content_id}/render"

    # ── 修改 ──────────────────────────────────────────────
    async def revise_content(self, content_id: str, instruction: str) -> Optional[ContentResponse]:
        result = await self.db.execute(select(Content).where(Content.id == content_id))
        row = result.scalar_one_or_none()
        if not row or not row.body:
            return None

        start_ms = int(time.time() * 1000)
        try:
            llm_resp = await llm_revise(original_content=row.body, instruction=instruction)
            await self.db.execute(
                update(Content).where(Content.id == content_id).values(
                    body=llm_resp.content,
                    word_count=len(llm_resp.content),
                    llm_provider=llm_resp.provider,
                    llm_model=llm_resp.model,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            self.db.add(LLMUsageLog(
                content_id=content_id, provider=llm_resp.provider, model=llm_resp.model,
                operation="revise", input_tokens=llm_resp.usage.input_tokens,
                output_tokens=llm_resp.usage.output_tokens,
                cost_cny=llm_resp.usage.estimated_cost_cny,
                latency_ms=int(time.time() * 1000) - start_ms, success=True,
            ))
            await self.db.commit()
            await self.db.refresh(row)
            return self._to_response(row)
        except Exception as e:
            logger.error(f"修改内容 {content_id} 失败: {e}")
            await self.db.rollback()
            return None

    # ── HTML 预览渲染 ──────────────────────────────────────
    async def render_content(self, content_id: str) -> Optional[str]:
        result = await self.db.execute(select(Content).where(Content.id == content_id))
        row = result.scalar_one_or_none()
        if not row or not row.body:
            return None
        return _md_to_html(row.title, row.body)

    @staticmethod
    def _to_response(row: Content) -> ContentResponse:
        return ContentResponse(
            content_id=row.id,
            title=row.title,
            content_type=ContentType(row.content_type),
            status=row.status,
            preview_url=f"/api/v1/content/{row.id}/render" if row.body else None,
            word_count=row.word_count,
            created_at=row.created_at or datetime.now(timezone.utc),
            ai_summary=(row.body[:200] + "…") if row.body and len(row.body) > 200 else row.body,
        )


def _md_to_html(title: str, body: str) -> str:
    html = body
    for i in range(6, 0, -1):
        html = re.sub(rf"^{'#'*i} (.+)$", rf"<h{i}>\1</h{i}>", html, flags=re.MULTILINE)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html)
    paras = html.split("\n\n")
    html = "\n".join(
        p if p.strip().startswith("<") else f"<p>{p.strip()}</p>"
        for p in paras if p.strip()
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>body{{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;padding:0 20px;line-height:1.8;color:#333}}
h1,h2,h3{{color:#111}}code{{background:#f5f5f5;padding:2px 6px;border-radius:3px}}img{{max-width:100%}}</style>
</head><body><h1>{title}</h1>{html}</body></html>"""
