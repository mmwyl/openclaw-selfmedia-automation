"""
品牌配置 & Prompt 精调 API（Sprint 4）
GET  /api/v1/brand/config           - 查看当前品牌配置
PUT  /api/v1/brand/config           - 更新品牌配置（运行时热更新）
POST /api/v1/brand/test-prompt      - 测试 Prompt 效果
GET  /api/v1/brand/prompt-templates - 查看内置 Prompt 模板
PUT  /api/v1/brand/prompt-templates/{type} - 覆盖某类型的 Prompt 模板
"""
from typing import Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.core.llm.router import get_router
from app.core.llm.content_builder import SYSTEM_PROMPTS, CONTENT_TYPE_FALLBACK

router = APIRouter()

# 运行时 Prompt 覆盖存储（重启后失效，持久化需写 DB）
_custom_prompts: Dict[str, str] = {}
_brand_override: Dict[str, str] = {}


class BrandConfig(BaseModel):
    brand_name: Optional[str] = None
    brand_tone: Optional[str] = None
    brand_product_keywords: Optional[str] = None
    default_llm_provider: Optional[str] = None
    default_llm_model: Optional[str] = None


class PromptOverride(BaseModel):
    content_type: str
    system_prompt: str
    description: Optional[str] = None


class TestPromptRequest(BaseModel):
    topic: str
    content_type: str = "article"
    provider: Optional[str] = None
    model: Optional[str] = None
    extra_instructions: Optional[str] = None


@router.get("/config", summary="查看品牌配置")
async def get_brand_config():
    return {
        "brand_name":    _brand_override.get("brand_name", settings.BRAND_NAME),
        "brand_tone":    _brand_override.get("brand_tone", settings.BRAND_TONE),
        "brand_keywords":_brand_override.get("brand_product_keywords", settings.BRAND_PRODUCT_KEYWORDS),
        "default_llm_provider": _brand_override.get("default_llm_provider", settings.DEFAULT_LLM_PROVIDER),
        "default_llm_model":    _brand_override.get("default_llm_model", settings.DEFAULT_LLM_MODEL),
        "available_providers":  get_router().available_providers(),
    }


@router.put("/config", summary="更新品牌配置（运行时热更新）")
async def update_brand_config(config: BrandConfig):
    """更新运行时品牌配置，无需重启服务"""
    updated = {}
    if config.brand_name is not None:
        _brand_override["brand_name"] = config.brand_name
        updated["brand_name"] = config.brand_name
    if config.brand_tone is not None:
        _brand_override["brand_tone"] = config.brand_tone
        updated["brand_tone"] = config.brand_tone
    if config.brand_product_keywords is not None:
        _brand_override["brand_product_keywords"] = config.brand_product_keywords
        updated["brand_product_keywords"] = config.brand_product_keywords
    if config.default_llm_provider is not None:
        _brand_override["default_llm_provider"] = config.default_llm_provider
        updated["default_llm_provider"] = config.default_llm_provider
    if config.default_llm_model is not None:
        _brand_override["default_llm_model"] = config.default_llm_model
        updated["default_llm_model"] = config.default_llm_model
    return {"status": "ok", "updated": updated}


@router.get("/prompt-templates", summary="查看所有内置 Prompt 模板")
async def get_prompt_templates():
    result = {}
    for ct, prompt in SYSTEM_PROMPTS.items():
        result[ct] = {
            "system_prompt": _custom_prompts.get(ct, prompt),
            "is_customized": ct in _custom_prompts,
            "fallback_chain": CONTENT_TYPE_FALLBACK.get(ct, []),
        }
    return result


@router.put("/prompt-templates/{content_type}", summary="覆盖指定类型的 System Prompt")
async def override_prompt(content_type: str, body: PromptOverride):
    if content_type not in SYSTEM_PROMPTS:
        raise HTTPException(
            status_code=404,
            detail=f"未知内容类型 {content_type}，支持：{list(SYSTEM_PROMPTS.keys())}",
        )
    _custom_prompts[content_type] = body.system_prompt
    # 同步更新到 content_builder（运行时修改）
    SYSTEM_PROMPTS[content_type] = body.system_prompt
    return {"status": "ok", "content_type": content_type, "prompt_length": len(body.system_prompt)}


@router.delete("/prompt-templates/{content_type}", summary="恢复默认 Prompt")
async def reset_prompt(content_type: str):
    if content_type in _custom_prompts:
        del _custom_prompts[content_type]
    return {"status": "ok", "message": f"{content_type} 已恢复默认 Prompt"}


@router.post("/test-prompt", summary="测试 Prompt 效果（快速验证）")
async def test_prompt(req: TestPromptRequest):
    """用简短主题快速测试当前 Prompt 配置，返回前 500 字"""
    from app.core.llm.content_builder import generate_content
    router_llm = get_router()
    available = router_llm.available_providers()
    if not available:
        raise HTTPException(status_code=503, detail="没有可用的 LLM provider，请先配置 API Key")

    try:
        resp = await generate_content(
            topic=req.topic,
            content_type=req.content_type,
            brand_name=_brand_override.get("brand_name", settings.BRAND_NAME),
            brand_tone=_brand_override.get("brand_tone", settings.BRAND_TONE),
            extra_instructions=req.extra_instructions or "",
            word_count=500,
            preferred_provider=req.provider,
            preferred_model=req.model,
        )
        preview = resp.content[:500] + ("…" if len(resp.content) > 500 else "")
        return {
            "status": "ok",
            "provider": resp.provider,
            "model": resp.model,
            "preview": preview,
            "tokens": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens},
            "cost_cny": resp.usage.estimated_cost_cny,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
