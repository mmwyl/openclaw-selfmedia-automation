"""内容生产 API 测试"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_create_content_accepted(client):
    """创建内容请求应返回 202 Accepted"""
    mock_resp = MagicMock()
    mock_resp.content = "测试文章内容"
    mock_resp.provider = "kimi"
    mock_resp.model = "moonshot-v1-8k"
    mock_resp.usage = MagicMock(
        input_tokens=100, output_tokens=500, estimated_cost_cny=0.001
    )

    with patch(
        "app.services.content_service.llm_generate",
        new_callable=AsyncMock,
        return_value=mock_resp,
    ):
        resp = await client.post("/api/v1/content/create", json={
            "topic": "测试文章",
            "content_type": "article",
            "target_platforms": ["wechat"],
        })

    assert resp.status_code == 202
    data = resp.json()
    assert "content_id" in data
    assert data["status"] == "generating"


@pytest.mark.asyncio
async def test_get_content_not_found(client):
    resp = await client.get("/api/v1/content/nonexistent-id")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_analytics_summary(client):
    resp = await client.get("/api/v1/analytics/summary", params={"period": "last_week"})
    assert resp.status_code == 200
    data = resp.json()
    assert "summary" in data
    assert "by_platform" in data
    assert "generated_at" in data


@pytest.mark.asyncio
async def test_get_trending(client):
    with patch(
        "app.services.trending_service.TrendingService._from_aitoearn",
        new_callable=AsyncMock,
        return_value=[],
    ), patch(
        "app.services.trending_service.TrendingService._from_local_analytics",
        new_callable=AsyncMock,
        return_value=[],
    ), patch(
        "app.services.trending_service.TrendingService._from_llm",
        new_callable=AsyncMock,
        return_value=[],
    ):
        resp = await client.get("/api/v1/trending/topics", params={"count": 5})
    assert resp.status_code == 200
    data = resp.json()
    assert "topics" in data
    assert isinstance(data["topics"], list)


@pytest.mark.asyncio
async def test_list_llm_providers(client):
    resp = await client.get("/api/v1/llm/providers")
    assert resp.status_code == 200
    data = resp.json()
    assert "kimi" in data
    assert "glm" in data
    assert "minimax" in data
    assert "qwen" in data


@pytest.mark.asyncio
async def test_analytics_ingest(client):
    """测试数据写入接口"""
    from datetime import datetime, timezone
    resp = await client.post("/api/v1/analytics/ingest", json={
        "platform": "wechat",
        "stat_date": datetime.now(timezone.utc).isoformat(),
        "views": 1000,
        "likes": 50,
        "comments": 20,
    })
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_brand_config(client):
    """测试品牌配置读写"""
    # 读取当前配置
    resp = await client.get("/api/v1/brand/config")
    assert resp.status_code == 200

    # 更新配置
    resp = await client.put("/api/v1/brand/config", json={
        "brand_name": "测试品牌",
        "brand_tone": "专业、简洁",
    })
    assert resp.status_code == 200
    assert resp.json()["updated"]["brand_name"] == "测试品牌"


@pytest.mark.asyncio
async def test_mcp_list_tools(client):
    """MCP 工具列表"""
    resp = await client.get("/api/v1/mcp/tools")
    assert resp.status_code == 200
    data = resp.json()
    assert "tools" in data
    tool_names = [t["name"] for t in data["tools"]]
    assert "create_content" in tool_names
    assert "publish_content" in tool_names
    assert "get_analytics" in tool_names
    assert "get_trending" in tool_names
