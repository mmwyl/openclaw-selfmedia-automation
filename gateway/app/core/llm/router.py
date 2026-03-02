"""
LLM 统一路由器 v2
- 统一入口，所有 AI 内容生成都经过此路由
- 自动 fallback：主模型失败按优先级切换备用
- 限速处理：Kimi 温度自动 clamp，GLM thinking mode 注入
- 用量统计：记录每次调用 token 消耗和费用估算
"""
import logging
import os
import time
from typing import AsyncIterator, List, Optional

import httpx
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from .providers import PROVIDERS, ModelSpec, ProviderConfig, get_model, get_provider

logger = logging.getLogger(__name__)


class LLMUsage:
    def __init__(self, provider: str, model: str, input_tokens: int, output_tokens: int):
        self.provider = provider
        self.model = model
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.estimated_cost_cny = 0.0


class LLMResponse:
    def __init__(self, content: str, usage: LLMUsage, provider: str, model: str):
        self.content = content
        self.usage = usage
        self.provider = provider
        self.model = model


class LLMRouter:
    def __init__(self):
        self._clients: dict[str, AsyncOpenAI] = {}

    def _get_client(self, provider_name: str) -> Optional[AsyncOpenAI]:
        if provider_name in self._clients:
            return self._clients[provider_name]
        provider = get_provider(provider_name)
        if not provider:
            return None
        api_key = os.getenv(provider.api_key_env, "")
        if not api_key:
            return None
        client = AsyncOpenAI(
            api_key=api_key,
            base_url=provider.base_url,
            timeout=httpx.Timeout(120.0, connect=10.0),
            max_retries=0,
        )
        self._clients[provider_name] = client
        return client

    async def chat(
        self,
        messages: List[dict],
        provider: str,
        model: Optional[str],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        fallback_chain: Optional[List[tuple]] = None,
        extra_kwargs: Optional[dict] = None,
    ) -> LLMResponse:
        # 如果 model 为 None，取该 provider 第一个模型
        if model is None:
            cfg = get_provider(provider)
            model = cfg.models[0].model_id if cfg and cfg.models else "gpt-4o"

        chain = [(provider, model)] + (fallback_chain or [])
        for attempt_provider, attempt_model in chain:
            try:
                return await self._call_single(
                    messages=messages,
                    provider_name=attempt_provider,
                    model_id=attempt_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    extra_kwargs=extra_kwargs or {},
                )
            except Exception as e:
                logger.warning(f"[{attempt_provider}/{attempt_model}] 失败: {type(e).__name__}: {e}")
                if (attempt_provider, attempt_model) == chain[-1]:
                    raise
        raise RuntimeError("所有 provider 均不可用")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        reraise=True,
    )
    async def _call_single(
        self,
        messages: List[dict],
        provider_name: str,
        model_id: str,
        temperature: float,
        max_tokens: Optional[int],
        extra_kwargs: dict,
    ) -> LLMResponse:
        client = self._get_client(provider_name)
        if not client:
            raise RuntimeError(f"Provider {provider_name} 不可用（API Key 未配置）")

        provider_cfg = get_provider(provider_name)
        model_spec = get_model(provider_name, model_id)

        kwargs = dict(
            model=model_id,
            messages=messages,
            temperature=self._clamp_temperature(temperature, provider_cfg),
            max_tokens=max_tokens or (model_spec.max_output_tokens if model_spec else 4096),
            **extra_kwargs,
        )
        if model_spec and model_spec.extra_body:
            kwargs["extra_body"] = {**model_spec.extra_body, **kwargs.get("extra_body", {})}

        start = time.time()
        logger.info(f"[LLM] {provider_name}/{model_id} | {len(messages)} msgs")
        response = await client.chat.completions.create(**kwargs)
        elapsed = time.time() - start

        content = response.choices[0].message.content or ""
        usage_data = response.usage
        usage = LLMUsage(
            provider=provider_name,
            model=model_id,
            input_tokens=usage_data.prompt_tokens if usage_data else 0,
            output_tokens=usage_data.completion_tokens if usage_data else 0,
        )
        if model_spec and usage_data:
            usage.estimated_cost_cny = (
                usage_data.prompt_tokens / 1_000_000 * model_spec.cost_per_1m_input
                + usage_data.completion_tokens / 1_000_000 * model_spec.cost_per_1m_output
            )
        logger.info(
            f"[LLM] {provider_name}/{model_id} done | "
            f"{elapsed:.1f}s | {usage.input_tokens}+{usage.output_tokens} tokens"
        )
        return LLMResponse(content=content, usage=usage, provider=provider_name, model=model_id)

    async def stream_chat(
        self,
        messages: List[dict],
        provider: str,
        model: str,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        client = self._get_client(provider)
        if not client:
            raise RuntimeError(f"Provider {provider} 不可用")
        provider_cfg = get_provider(provider)
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=self._clamp_temperature(temperature, provider_cfg),
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    @staticmethod
    def _clamp_temperature(temp: float, provider: Optional[ProviderConfig]) -> float:
        if provider is None:
            return temp
        return min(temp, provider.max_temperature)

    def available_providers(self) -> List[str]:
        return [name for name, cfg in PROVIDERS.items() if os.getenv(cfg.api_key_env)]

    async def health_check(self) -> dict:
        results = {}
        for provider_name in self.available_providers():
            try:
                cfg = PROVIDERS[provider_name]
                resp = await self._call_single(
                    messages=[{"role": "user", "content": "hi"}],
                    provider_name=provider_name,
                    model_id=cfg.models[0].model_id,
                    temperature=0.1,
                    max_tokens=10,
                    extra_kwargs={},
                )
                results[provider_name] = {"status": "ok", "model": resp.model}
            except Exception as e:
                results[provider_name] = {"status": "error", "error": str(e)}
        return results


_router: Optional[LLMRouter] = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router
