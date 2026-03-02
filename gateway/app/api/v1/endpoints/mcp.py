"""
MCP (Model Context Protocol) HTTP 端点
GET  /api/v1/mcp/tools           - 列出所有可用工具
POST /api/v1/mcp/tools/call      - 调用指定工具
GET  /api/v1/mcp/manifest        - MCP 清单（claude_desktop_config 格式）
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Any, Dict, Optional

from app.mcp.server import MCP_TOOLS, execute_tool

router = APIRouter()


class ToolCallRequest(BaseModel):
    name: str
    arguments: Dict[str, Any] = {}


@router.get("/tools", summary="列出所有 MCP 工具")
async def list_tools():
    return {"tools": MCP_TOOLS, "total": len(MCP_TOOLS)}


@router.post("/tools/call", summary="调用 MCP 工具")
async def call_tool(request: ToolCallRequest):
    result = await execute_tool(request.name, request.arguments)
    return {
        "tool": request.name,
        "result": result,
        "isError": "error" in result if isinstance(result, dict) else False,
    }


@router.get("/manifest", summary="MCP 服务清单（用于 claude_desktop_config）")
async def mcp_manifest():
    return {
        "name": "openclaw-selfmedia",
        "version": "1.0.0",
        "description": "OpenClaw 自媒体自动化运营平台 MCP Server",
        "tools": MCP_TOOLS,
        "transport": "http",
        "endpoint": "/api/v1/mcp/tools/call",
    }
