"""LLM 路由器单元测试"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.llm.providers import get_provider, get_model, find_best_model, PROVIDERS
from app.core.llm.router import LLMRouter, LLMUsage, LLMResponse


def test_providers_registered():
    """所有关键 provider 已注册"""
    for name in ["kimi", "glm", "minimax", "qwen", "openai", "anthropic"]:
        assert name in PROVIDERS, f"{name} 未注册"


def test_get_provider():
    kimi = get_provider("kimi")
    assert kimi is not None
    assert kimi.api_key_env == "MOONSHOT_API_KEY"
    assert "moonshot" in kimi.base_url


def test_provider_models_not_empty():
    for name, cfg in PROVIDERS.items():
        assert len(cfg.models) > 0, f"{name} 没有模型"


def test_find_best_model_article():
    provider, model = find_best_model("article")
    assert provider in PROVIDERS
    prov = get_provider(provider)
    model_spec = get_model(provider, model)
    assert model_spec is not None
    assert "article" in model_spec.recommended_for


def test_temperature_clamp():
    router = LLMRouter()
    kimi_cfg = get_provider("kimi")
    assert router._clamp_temperature(1.5, kimi_cfg) == 1.0
    assert router._clamp_temperature(0.7, kimi_cfg) == 0.7


@pytest.mark.asyncio
async def test_router_available_providers_empty(monkeypatch):
    """无 API Key 时，available_providers 返回空列表"""
    # 清空所有 API Key 环境变量
    for name, cfg in PROVIDERS.items():
        monkeypatch.delenv(cfg.api_key_env, raising=False)

    router = LLMRouter()
    router._clients = {}
    available = router.available_providers()
    assert available == []


@pytest.mark.asyncio
async def test_llm_usage_cost_calculation():
    usage = LLMUsage("qwen", "qwen3.5-flash", 10000, 5000)
    model_spec = get_model("qwen", "qwen3.5-flash")
    if model_spec:
        usage.estimated_cost_cny = (
            10000 / 1_000_000 * model_spec.cost_per_1m_input
            + 5000 / 1_000_000 * model_spec.cost_per_1m_output
        )
    assert usage.estimated_cost_cny >= 0
