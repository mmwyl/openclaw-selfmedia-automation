from fastapi import APIRouter
from app.api.v1.endpoints import (
    content, analytics, publish, trending,
    reports, webhooks, llm, brand, insights, mcp,
)

api_router = APIRouter()

api_router.include_router(content.router,   prefix="/content",   tags=["📝 内容生产"])
api_router.include_router(publish.router,   prefix="/publish",   tags=["📤 内容发布"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["📊 数据分析"])
api_router.include_router(trending.router,  prefix="/trending",  tags=["🔥 热点选题"])
api_router.include_router(reports.router,   prefix="/reports",   tags=["📈 运营报告"])
api_router.include_router(webhooks.router,  prefix="/webhooks",  tags=["🔔 Bot 回调"])
api_router.include_router(llm.router,       prefix="/llm",       tags=["🤖 LLM 管理"])
api_router.include_router(brand.router,     prefix="/brand",     tags=["🎨 品牌配置"])
api_router.include_router(insights.router,  prefix="/insights",  tags=["💡 数据洞察"])
api_router.include_router(mcp.router,       prefix="/mcp",       tags=["🔌 MCP 工具"])
