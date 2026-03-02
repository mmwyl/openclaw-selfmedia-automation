"""
数据洞察 & 选题闭环 API（Sprint 4）
POST /api/v1/insights/from-analytics  - 分析历史数据生成选题建议
POST /api/v1/insights/from-comments   - 分析评论生成内容优化建议
GET  /api/v1/insights/content-gaps    - 发现内容空白点
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.llm.router import get_router
from app.services.analytics_service import AnalyticsService

router = APIRouter()


class InsightRequest(BaseModel):
    period: str = "last_month"
    focus: Optional[str] = None      # 聚焦方向，如"互动率提升""涨粉策略"
    count: int = 5


@router.post("/from-analytics", summary="从历史数据生成选题建议")
async def insights_from_analytics(req: InsightRequest, db: AsyncSession = Depends(get_db)):
    """分析近期最佳内容，用 LLM 生成下一步选题策略"""
    analytics = AnalyticsService(db)
    top = await analytics.get_top_content(req.period, limit=10)
    summary = await analytics.get_summary(req.period)

    top_titles = [f"- {i['title']}（曝光{i['total_reach']:,}，互动{i['engagement']:,}）"
                  for i in top.get("top_content", [])]
    s = summary.summary
    platform_perf = "\n".join(
        f"- {p.platform}: 曝光{p.views+p.plays:,} 互动{p.likes+p.comments:,}"
        for p in summary.by_platform
    )

    focus_str = f"，重点关注：{req.focus}" if req.focus else ""
    prompt = f"""你是自媒体运营策略专家{focus_str}。

近期数据摘要（{req.period}）：
总曝光：{s.get('total_views',0)+s.get('total_plays',0):,}，新增粉丝：{s.get('total_followers_gained',0):,}

各平台表现：
{platform_perf or '暂无数据'}

表现最好的内容：
{chr(10).join(top_titles) or '暂无数据'}

请根据以上数据，给出 {req.count} 个下周最值得创作的选题建议，要求：
1. 每个选题说明为什么基于数据推荐
2. 给出具体的创作角度（差异化）
3. 推荐发布平台

以 JSON 数组返回，每项：title, reason, angle, platforms, priority(1-5)
只返回 JSON，不要其他文字。"""

    llm = get_router()
    available = llm.available_providers()
    if not available:
        return {"suggestions": [], "note": "请配置 LLM API Key 以启用智能分析"}

    try:
        import json, re
        resp = await llm.chat(
            messages=[{"role": "user", "content": prompt}],
            provider=available[0],
            model=None,
            max_tokens=1500,
            temperature=0.7,
        )
        text = resp.content.strip()
        m = re.search(r"\[.*\]", text, re.DOTALL)
        suggestions = json.loads(m.group(0)) if m else []
        return {
            "period": req.period,
            "data_basis": {
                "total_reach": s.get('total_views',0) + s.get('total_plays',0),
                "top_count": len(top_titles),
            },
            "suggestions": suggestions,
            "generated_by": f"{resp.provider}/{resp.model}",
        }
    except Exception as e:
        return {"suggestions": [], "error": str(e)}


@router.post("/from-comments", summary="从用户评论生成内容优化建议")
async def insights_from_comments(req: InsightRequest, db: AsyncSession = Depends(get_db)):
    """分析用户评论关键词，生成内容优化和选题建议"""
    from app.schemas.content import SearchCommentsRequest
    analytics = AnalyticsService(db)
    comment_data = await analytics.analyze_comments(
        SearchCommentsRequest(date_range=req.period, limit=500)
    )

    keywords = [kw["word"] for kw in comment_data.get("keywords", [])[:20]]
    if not keywords:
        return {"suggestions": [], "note": "暂无评论数据，请先运行 MediaCrawler 采集"}

    prompt = f"""用户评论高频关键词：{', '.join(keywords)}

请分析这些关键词，给出 {req.count} 条内容创作建议：
1. 用户最关注的痛点/需求是什么
2. 针对每个痛点推荐具体选题
3. 建议内容形式（文章/视频/图文）

以 JSON 数组返回，每项：insight（洞察）, topic（选题）, format（形式）, reason
只返回 JSON。"""

    llm = get_router()
    available = llm.available_providers()
    if not available:
        return {"keywords": keywords, "suggestions": [], "note": "请配置 LLM API Key"}

    try:
        import json, re
        resp = await llm.chat(
            messages=[{"role": "user", "content": prompt}],
            provider=available[0],
            model=None,
            max_tokens=1200,
            temperature=0.7,
        )
        text = resp.content.strip()
        m = re.search(r"\[.*\]", text, re.DOTALL)
        suggestions = json.loads(m.group(0)) if m else []
        return {
            "top_keywords": keywords[:10],
            "suggestions": suggestions,
            "generated_by": f"{resp.provider}/{resp.model}",
        }
    except Exception as e:
        return {"keywords": keywords, "suggestions": [], "error": str(e)}


@router.get("/content-gaps", summary="发现内容空白点")
async def content_gaps(period: str = "last_month", db: AsyncSession = Depends(get_db)):
    """对比各平台表现，找出被忽视但可能高潜力的内容方向"""
    analytics = AnalyticsService(db)
    summary = await analytics.get_summary(period)
    top = await analytics.get_top_content(period, limit=20)

    # 统计各 content_type 的比例
    from collections import Counter
    type_counter: Counter = Counter()
    for item in top.get("top_content", []):
        ct = item.get("content_type", "unknown")
        type_counter[ct] += 1

    llm = get_router()
    available = llm.available_providers()
    if not available:
        return {"gaps": [], "note": "请配置 LLM API Key"}

    platform_list = [p.platform for p in summary.by_platform]
    content_dist  = dict(type_counter)

    prompt = f"""当前运营的平台：{', '.join(platform_list) or '无数据'}
近期内容类型分布：{content_dist or '无数据'}

请分析可能的内容空白点，给出 3-5 条建议。以 JSON 数组返回，每项：
gap（空白点描述）, opportunity（机会分析）, action（建议行动）
只返回 JSON。"""

    try:
        import json, re
        resp = await llm.chat(
            messages=[{"role": "user", "content": prompt}],
            provider=available[0],
            model=None,
            max_tokens=800,
            temperature=0.8,
        )
        m = re.search(r"\[.*\]", resp.content.strip(), re.DOTALL)
        gaps = json.loads(m.group(0)) if m else []
        return {"period": period, "gaps": gaps, "generated_by": f"{resp.provider}/{resp.model}"}
    except Exception as e:
        return {"gaps": [], "error": str(e)}
