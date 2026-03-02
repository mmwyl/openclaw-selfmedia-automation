"""
LLM 管理端点
GET  /api/v1/llm/providers          - 列出所有支持的提供商和模型
GET  /api/v1/llm/providers/available - 列出已配置 API Key 的可用提供商
POST /api/v1/llm/health             - 检查各提供商连通性
POST /api/v1/llm/test               - 快速测试指定模型
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.core.llm import PROVIDERS, get_router, list_available_providers

router = APIRouter()


@router.get(
    "/providers",
    summary="所有支持的提供商和模型",
    description="返回完整的提供商注册表，包含每个模型的规格和推荐场景",
)
async def list_providers():
    result = {}
    for name, cfg in PROVIDERS.items():
        result[name] = {
            "display_name": cfg.display_name,
            "base_url": cfg.base_url,
            "api_key_env": cfg.api_key_env,
            "models": [
                {
                    "model_id": m.model_id,
                    "display_name": m.display_name,
                    "context_window": m.context_window,
                    "max_output_tokens": m.max_output_tokens,
                    "supports_vision": m.supports_vision,
                    "supports_function_call": m.supports_function_call,
                    "cost_per_1m_input": m.cost_per_1m_input,
                    "recommended_for": m.recommended_for,
                }
                for m in cfg.models
            ],
        }
    return result


@router.get(
    "/providers/available",
    summary="已配置的可用提供商",
    description="只返回已设置 API Key 的提供商列表",
)
async def list_available():
    llm = get_router()
    available = llm.available_providers()
    return {
        "available": available,
        "total_configured": len(available),
        "tip": "在 .env 中设置对应的 API Key 环境变量即可启用更多提供商",
    }


@router.post(
    "/health",
    summary="提供商健康检查",
    description="向所有已配置的提供商发送一个最小测试请求，验证连通性。注意：会产生少量 token 费用。",
)
async def health_check():
    llm = get_router()
    results = await llm.health_check()
    all_ok = all(v.get("status") == "ok" for v in results.values())
    return {
        "overall": "ok" if all_ok else "partial",
        "providers": results,
    }


class TestRequest(BaseModel):
    provider: str
    model: str
    prompt: str = "用一句话介绍你自己"
    temperature: float = 0.7


@router.post(
    "/test",
    summary="快速测试指定模型",
    description="向指定 provider/model 发送一条测试消息，验证 API Key 是否正确以及模型是否可用",
)
async def test_model(request: TestRequest):
    llm = get_router()
    try:
        response = await llm.chat(
            messages=[{"role": "user", "content": request.prompt}],
            provider=request.provider,
            model=request.model,
            temperature=request.temperature,
            max_tokens=200,
        )
        return {
            "status": "ok",
            "provider": response.provider,
            "model": response.model,
            "response": response.content,
            "tokens": {
                "input": response.usage.input_tokens,
                "output": response.usage.output_tokens,
            },
            "estimated_cost_cny": response.usage.estimated_cost_cny,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"调用失败: {str(e)}")
