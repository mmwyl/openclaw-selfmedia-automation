"""
OpenClaw MCP Server
把 Gateway 的核心能力暴露为 MCP Tools，供 Claude / OpenClaw Agent 调用。

工具列表：
  create_content      生成内容
  preview_content     获取内容预览 URL
  publish_content     发布到平台
  get_publish_status  查询发布状态
  get_analytics       获取运营数据
  get_trending        获取热点选题
  schedule_post       定时发布
  generate_report     生成并推送周报
  search_comments     分析用户评论
  revise_content      修改内容
"""
import json
import logging
import os
from typing import Any, Dict, List

import httpx

logger = logging.getLogger(__name__)

GATEWAY_BASE = os.getenv("GATEWAY_INTERNAL_URL", "http://gateway:8000/api/v1")
_client: httpx.AsyncClient | None = None


def _gw() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            base_url=GATEWAY_BASE,
            timeout=httpx.Timeout(90.0, connect=5.0),
        )
    return _client


# ─────────────────────────────────────────────────────────
# MCP Tool 定义
# ─────────────────────────────────────────────────────────

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "create_content",
        "description": "根据主题和要求用 AI 生成内容（文章/小红书/视频脚本）。返回 content_id，可用于后续预览和发布。",
        "inputSchema": {
            "type": "object",
            "required": ["topic"],
            "properties": {
                "topic": {"type": "string", "description": "内容主题或标题"},
                "content_type": {
                    "type": "string",
                    "enum": ["article", "xhs_post", "video_script", "short_video"],
                    "default": "article",
                    "description": "内容类型",
                },
                "target_platforms": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "目标发布平台列表，如 ['wechat','zhihu']",
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "重点关键词",
                },
                "word_count": {"type": "integer", "description": "目标字数（文章类）", "default": 1500},
                "extra_instructions": {"type": "string", "description": "额外创作要求"},
            },
        },
    },
    {
        "name": "preview_content",
        "description": "获取已生成内容的 HTML 预览链接。先轮询状态，就绪后返回预览 URL。",
        "inputSchema": {
            "type": "object",
            "required": ["content_id"],
            "properties": {
                "content_id": {"type": "string", "description": "内容 ID（create_content 返回）"},
            },
        },
    },
    {
        "name": "revise_content",
        "description": "根据修改指令调整已生成内容的正文，无需重新生成全文。",
        "inputSchema": {
            "type": "object",
            "required": ["content_id", "instruction"],
            "properties": {
                "content_id": {"type": "string"},
                "instruction": {"type": "string", "description": "修改要求，如「把标题改得更吸引人」「在第二段加入数据支撑」"},
            },
        },
    },
    {
        "name": "publish_content",
        "description": "将内容发布到指定平台。支持立即发布或定时发布。",
        "inputSchema": {
            "type": "object",
            "required": ["content_id", "platforms"],
            "properties": {
                "content_id": {"type": "string"},
                "platforms": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "平台列表。可选：wechat/zhihu/douyin/bilibili/xiaohongshu/toutiao/baijiahao/shipinhao/kuaishou/all_graphic/all_video/all",
                },
                "schedule_time": {
                    "type": "string",
                    "description": "ISO 8601 格式的定时发布时间，如 '2026-03-10T09:00:00+08:00'。不填则立即发布。",
                },
                "tags": {"type": "array", "items": {"type": "string"}, "description": "标签"},
            },
        },
    },
    {
        "name": "get_publish_status",
        "description": "查询某条内容在各平台的发布状态和结果链接。",
        "inputSchema": {
            "type": "object",
            "required": ["content_id"],
            "properties": {
                "content_id": {"type": "string"},
            },
        },
    },
    {
        "name": "get_analytics",
        "description": "获取各平台运营数据汇总，包含曝光量、互动数、涨粉数、环比变化，以及 Top 内容排行。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "enum": ["last_week", "last_month", "last_quarter"],
                    "default": "last_week",
                    "description": "数据周期",
                },
                "platform": {"type": "string", "description": "可选：只看某一平台"},
            },
        },
    },
    {
        "name": "get_trending",
        "description": "获取当前热点选题推荐，包含热度评分、推荐理由和创作角度。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "内容分类，如「科技」「产品」「教程」"},
                "count": {"type": "integer", "default": 8, "description": "返回数量"},
            },
        },
    },
    {
        "name": "generate_report",
        "description": "生成运营周报/月报并推送到飞书或钉钉群。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "enum": ["last_week", "last_month"],
                    "default": "last_week",
                },
                "push_to": {
                    "type": "string",
                    "enum": ["feishu", "dingtalk", "both", "none"],
                    "default": "feishu",
                    "description": "推送目标",
                },
            },
        },
    },
    {
        "name": "search_comments",
        "description": "分析用户评论关键词，挖掘用户痛点和内容优化方向。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platforms": {"type": "array", "items": {"type": "string"}},
                "date_range": {"type": "string", "enum": ["last_week", "last_month"], "default": "last_week"},
                "sentiment": {"type": "string", "enum": ["positive", "negative", "neutral"]},
            },
        },
    },
    {
        "name": "schedule_post",
        "description": "设置内容定时发布任务。",
        "inputSchema": {
            "type": "object",
            "required": ["content_id", "platforms", "schedule_time"],
            "properties": {
                "content_id": {"type": "string"},
                "platforms": {"type": "array", "items": {"type": "string"}},
                "schedule_time": {"type": "string", "description": "ISO 8601 发布时间"},
            },
        },
    },
]


# ─────────────────────────────────────────────────────────
# MCP Tool 执行
# ─────────────────────────────────────────────────────────

async def execute_tool(name: str, arguments: Dict[str, Any]) -> Any:
    """执行 MCP 工具，返回结构化结果"""
    gw = _gw()
    try:
        if name == "create_content":
            resp = await gw.post("/content/create", json={
                "topic": arguments["topic"],
                "content_type": arguments.get("content_type", "article"),
                "target_platforms": arguments.get("target_platforms", ["wechat"]),
                "keywords": arguments.get("keywords"),
                "word_count": arguments.get("word_count", 1500),
                "extra_instructions": arguments.get("extra_instructions"),
                "brand_tone": "professional",
            })
            resp.raise_for_status()
            data = resp.json()
            return {
                "content_id": data["content_id"],
                "status": data["status"],
                "message": f"内容生成中，content_id: {data['content_id']}。使用 preview_content 查看就绪状态。",
            }

        elif name == "preview_content":
            content_id = arguments["content_id"]
            resp = await gw.get(f"/content/{content_id}")
            resp.raise_for_status()
            data = resp.json()
            return {
                "content_id": content_id,
                "status": data["status"],
                "title": data.get("title"),
                "word_count": data.get("word_count"),
                "preview_url": data.get("preview_url"),
                "summary": data.get("ai_summary"),
            }

        elif name == "revise_content":
            resp = await gw.put(
                f"/content/{arguments['content_id']}",
                params={"instruction": arguments["instruction"]},
            )
            resp.raise_for_status()
            return resp.json()

        elif name == "publish_content":
            payload = {
                "content_id": arguments["content_id"],
                "platforms": arguments["platforms"],
                "tags": arguments.get("tags", []),
            }
            if arguments.get("schedule_time"):
                payload["schedule_time"] = arguments["schedule_time"]
            resp = await gw.post("/publish/", json=payload)
            resp.raise_for_status()
            return resp.json()

        elif name == "get_publish_status":
            resp = await gw.get(f"/publish/content/{arguments['content_id']}")
            resp.raise_for_status()
            return resp.json()

        elif name == "get_analytics":
            resp = await gw.get("/analytics/summary", params={"period": arguments.get("period", "last_week")})
            resp.raise_for_status()
            return resp.json()

        elif name == "get_trending":
            resp = await gw.get("/trending/topics", params={
                "count": arguments.get("count", 8),
                "category": arguments.get("category"),
            })
            resp.raise_for_status()
            return resp.json()

        elif name == "generate_report":
            gen_resp = await gw.post("/reports/generate", json={
                "period": arguments.get("period", "last_week"),
                "format": "feishu_card",
            })
            gen_resp.raise_for_status()
            report_id = gen_resp.json().get("report_id")
            push_to = arguments.get("push_to", "feishu")
            if push_to != "none":
                await gw.post("/reports/push", params={"report_id": report_id, "target": push_to})
            return {"report_id": report_id, "status": "generating", "push_to": push_to}

        elif name == "search_comments":
            resp = await gw.post("/analytics/comments", json={
                "platforms": arguments.get("platforms"),
                "date_range": arguments.get("date_range", "last_week"),
                "sentiment": arguments.get("sentiment"),
                "limit": 500,
            })
            resp.raise_for_status()
            return resp.json()

        elif name == "schedule_post":
            resp = await gw.post("/publish/", json={
                "content_id": arguments["content_id"],
                "platforms": arguments["platforms"],
                "schedule_time": arguments["schedule_time"],
            })
            resp.raise_for_status()
            return resp.json()

        else:
            return {"error": f"未知工具: {name}"}

    except httpx.HTTPStatusError as e:
        logger.error(f"MCP tool {name} HTTP error: {e.response.status_code} {e.response.text[:200]}")
        return {"error": f"API 错误 {e.response.status_code}", "detail": e.response.text[:200]}
    except Exception as e:
        logger.error(f"MCP tool {name} error: {e}")
        return {"error": str(e)}
