"""
OpenClaw 自媒体自动化运营平台 - Gateway API
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import init_db
from app.core.logging import setup_logging

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动/关闭时的生命周期钩子"""
    await init_db()
    yield


app = FastAPI(
    title="OpenClaw 自媒体自动化运营平台 Gateway",
    description="""
## 🚀 API 文档

通过本 Gateway，OpenClaw Agent 可以调用以下能力：

- **内容生产**：AI 文章生成、视频脚本、配图生成
- **内容发布**：多平台一键发布、定时排期
- **数据采集**：各平台运营数据查询与分析
- **热点选题**：基于数据的智能选题推荐
- **报告生成**：周报/月报自动生成推送
    """,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── 中间件 ─────────────────────────────────────────────
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 路由 ───────────────────────────────────────────────
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["系统"])
async def health_check():
    return JSONResponse({"status": "ok", "version": "0.1.0"})
