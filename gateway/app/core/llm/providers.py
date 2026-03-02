"""
LLM 提供商注册表
新增提供商只需在 PROVIDERS 字典里加一条记录即可
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ModelSpec:
    """单个模型的规格描述"""
    model_id: str                          # 调用时传给 API 的 model 参数
    display_name: str                      # 展示名称
    context_window: int                    # 最大上下文 token 数
    max_output_tokens: int = 4096
    supports_vision: bool = False          # 是否支持图片输入
    supports_function_call: bool = True    # 是否支持 function calling
    cost_per_1m_input: float = 0.0        # 每百万 input token 费用（元/美元）
    cost_per_1m_output: float = 0.0
    recommended_for: List[str] = field(default_factory=list)   # article/script/xhs_post...
    # 部分模型需要特殊的额外参数（如 GLM 的 thinking mode）
    extra_body: Optional[Dict] = None


@dataclass
class ProviderConfig:
    """提供商配置"""
    name: str
    display_name: str
    base_url: str
    api_key_env: str           # 从哪个环境变量读取 API Key
    models: List[ModelSpec]
    # 部分提供商有特殊限制
    max_temperature: float = 2.0
    requires_system_as_user: bool = False   # 是否不支持 system role（需要转为 user）


# ═══════════════════════════════════════════════════════════
# 提供商注册表  ← 新增提供商只需在这里添加
# ═══════════════════════════════════════════════════════════
PROVIDERS: Dict[str, ProviderConfig] = {

    # ── Kimi (Moonshot AI) ─────────────────────────────────
    "kimi": ProviderConfig(
        name="kimi",
        display_name="Kimi (月之暗面)",
        base_url="https://api.moonshot.cn/v1",          # 国内服务器用 .cn
        api_key_env="MOONSHOT_API_KEY",
        max_temperature=1.0,   # Kimi 温度范围 [0,1]
        models=[
            ModelSpec(
                model_id="kimi-k2-0905-preview",
                display_name="Kimi K2",
                context_window=131072,
                max_output_tokens=8192,
                supports_function_call=True,
                cost_per_1m_input=0.0,
                cost_per_1m_output=0.0,
                recommended_for=["article", "video_script", "xhs_post"],
            ),
            ModelSpec(
                model_id="kimi-k2-turbo-preview",
                display_name="Kimi K2 Turbo",
                context_window=131072,
                max_output_tokens=8192,
                supports_function_call=True,
                recommended_for=["article", "short_content"],
            ),
            ModelSpec(
                model_id="moonshot-v1-128k",
                display_name="Kimi v1 128K",
                context_window=131072,
                max_output_tokens=4096,
                supports_function_call=True,
                recommended_for=["long_article"],
            ),
            ModelSpec(
                model_id="moonshot-v1-32k",
                display_name="Kimi v1 32K",
                context_window=32768,
                max_output_tokens=4096,
                cost_per_1m_input=1.0,
                cost_per_1m_output=1.0,
                recommended_for=["article"],
            ),
            ModelSpec(
                model_id="moonshot-v1-8k",
                display_name="Kimi v1 8K（快速/低价）",
                context_window=8192,
                max_output_tokens=4096,
                cost_per_1m_input=0.12,
                cost_per_1m_output=0.12,
                recommended_for=["short_content", "xhs_post"],
            ),
        ],
    ),

    # ── 智谱 GLM (Z.AI) ────────────────────────────────────
    "glm": ProviderConfig(
        name="glm",
        display_name="智谱 GLM (Z.AI)",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key_env="ZAI_API_KEY",
        models=[
            ModelSpec(
                model_id="glm-4.7",
                display_name="GLM-4.7（旗舰·MoE 358B）",
                context_window=200000,
                max_output_tokens=128000,
                supports_function_call=True,
                cost_per_1m_input=0.0,   # Coding Plan 包月制
                recommended_for=["article", "video_script", "long_content"],
                extra_body=None,          # thinking 可选开启
            ),
            ModelSpec(
                model_id="glm-4.5",
                display_name="GLM-4.5",
                context_window=128000,
                max_output_tokens=16384,
                supports_function_call=True,
                recommended_for=["article", "xhs_post"],
                extra_body={"thinking": {"type": "enabled"}},   # 开启推理模式
            ),
            ModelSpec(
                model_id="glm-4.5-air",
                display_name="GLM-4.5 Air（轻量快速）",
                context_window=128000,
                max_output_tokens=16384,
                supports_function_call=True,
                recommended_for=["short_content", "xhs_post"],
            ),
        ],
    ),

    # ── MiniMax ────────────────────────────────────────────
    "minimax": ProviderConfig(
        name="minimax",
        display_name="MiniMax",
        base_url="https://api.minimax.com/v1",
        api_key_env="MINIMAX_API_KEY",
        models=[
            ModelSpec(
                model_id="MiniMax-M2.5",
                display_name="MiniMax M2.5（旗舰）",
                context_window=1000000,
                max_output_tokens=8192,
                supports_function_call=True,
                cost_per_1m_input=0.0,
                recommended_for=["article", "long_content", "video_script"],
                extra_body={"reasoning_split": True},
            ),
            ModelSpec(
                model_id="MiniMax-M2.1",
                display_name="MiniMax M2.1",
                context_window=200000,
                max_output_tokens=8192,
                supports_function_call=True,
                recommended_for=["article", "xhs_post"],
            ),
            ModelSpec(
                model_id="MiniMax-M2.1-highspeed",
                display_name="MiniMax M2.1 高速版",
                context_window=200000,
                max_output_tokens=4096,
                recommended_for=["short_content", "xhs_post"],
            ),
        ],
    ),

    # ── 通义千问 (Alibaba DashScope) ───────────────────────
    "qwen": ProviderConfig(
        name="qwen",
        display_name="通义千问 (阿里云)",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        models=[
            ModelSpec(
                model_id="qwen3-max",
                display_name="Qwen3 Max（旗舰）",
                context_window=131072,
                max_output_tokens=8192,
                supports_function_call=True,
                recommended_for=["article", "video_script"],
            ),
            ModelSpec(
                model_id="qwen3.5-plus",
                display_name="Qwen3.5 Plus",
                context_window=131072,
                max_output_tokens=8192,
                supports_function_call=True,
                recommended_for=["article", "xhs_post"],
            ),
            ModelSpec(
                model_id="qwen3.5-flash",
                display_name="Qwen3.5 Flash（快速低价）",
                context_window=131072,
                max_output_tokens=8192,
                cost_per_1m_input=0.07,
                cost_per_1m_output=0.21,
                recommended_for=["short_content", "xhs_post"],
            ),
            ModelSpec(
                model_id="qwq-plus",
                display_name="QwQ Plus（深度推理）",
                context_window=131072,
                max_output_tokens=16384,
                supports_function_call=False,
                recommended_for=["analysis", "long_article"],
            ),
            ModelSpec(
                model_id="qwen3-coder-plus",
                display_name="Qwen3 Coder Plus（代码专精）",
                context_window=262144,
                max_output_tokens=16384,
                supports_function_call=True,
                recommended_for=["technical_article"],
            ),
        ],
    ),

    # ── OpenAI ─────────────────────────────────────────────
    "openai": ProviderConfig(
        name="openai",
        display_name="OpenAI",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        models=[
            ModelSpec(
                model_id="gpt-4o",
                display_name="GPT-4o",
                context_window=128000,
                max_output_tokens=4096,
                supports_vision=True,
                supports_function_call=True,
                recommended_for=["article", "video_script"],
            ),
            ModelSpec(
                model_id="gpt-4o-mini",
                display_name="GPT-4o Mini（低价）",
                context_window=128000,
                max_output_tokens=4096,
                supports_vision=True,
                cost_per_1m_input=0.15,
                cost_per_1m_output=0.60,
                recommended_for=["short_content", "xhs_post"],
            ),
        ],
    ),

    # ── Anthropic Claude ───────────────────────────────────
    "anthropic": ProviderConfig(
        name="anthropic",
        display_name="Anthropic Claude",
        base_url="https://api.anthropic.com/v1",
        api_key_env="ANTHROPIC_API_KEY",
        models=[
            ModelSpec(
                model_id="claude-sonnet-4-6",
                display_name="Claude Sonnet 4.6",
                context_window=200000,
                max_output_tokens=8192,
                supports_vision=True,
                supports_function_call=True,
                recommended_for=["article", "video_script", "long_content"],
            ),
        ],
    ),
}


def get_provider(name: str) -> Optional[ProviderConfig]:
    return PROVIDERS.get(name)


def get_model(provider_name: str, model_id: str) -> Optional[ModelSpec]:
    provider = PROVIDERS.get(provider_name)
    if not provider:
        return None
    return next((m for m in provider.models if m.model_id == model_id), None)


def list_available_providers() -> List[str]:
    """返回所有已注册的提供商名称"""
    return list(PROVIDERS.keys())


def find_best_model(content_type: str, prefer_cheap: bool = False) -> tuple[str, str]:
    """
    根据内容类型自动推荐最合适的 provider + model_id
    返回 (provider_name, model_id)
    """
    candidates = []
    for provider_name, provider in PROVIDERS.items():
        for model in provider.models:
            if content_type in model.recommended_for:
                score = model.cost_per_1m_input if prefer_cheap else -model.context_window
                candidates.append((score, provider_name, model.model_id))
    if not candidates:
        return "kimi", "kimi-k2-0905-preview"
    candidates.sort()
    _, pname, mid = candidates[0]
    return pname, mid
