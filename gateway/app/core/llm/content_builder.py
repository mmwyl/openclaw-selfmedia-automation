"""
内容生成构建器
把 LLMRouter 和内容 Prompt 模板结合，对外暴露简单的生成接口
"""
import logging
from typing import List, Optional

from .router import LLMResponse, get_router
from .providers import find_best_model

logger = logging.getLogger(__name__)

# ── 各内容类型的系统 Prompt ─────────────────────────────────
SYSTEM_PROMPTS = {
    "article": """你是一位专业的科技自媒体作者，擅长写作深度、实用、有洞察的图文文章。
文章结构要求：
1. 标题：吸引眼球，包含核心关键词，可使用数字或疑问句式
2. 开篇：用痛点或数据引入，100字内抓住读者
3. 正文：3-5个有小标题的章节，每章节有具体案例或数据
4. 结尾：总结核心观点，加行动召唤（CTA）
5. 附：3-5个适合该平台的标签（#格式）
输出格式为 Markdown。""",

    "xhs_post": """你是小红书爆款内容创作者，深谙平台用户喜好。
创作要求：
- 标题：15字内，含emoji，使用"合集/攻略/避坑/超好用"等高点击词
- 正文：500字内，分3-5段，每段有emoji，语气亲切真实
- 每段末尾可以有一句互动引导
- 结尾：5-8个精准标签
输出格式：先写标题（加【标题】前缀），再写正文。""",

    "video_script": """你是短视频脚本专家，熟悉抖音/B站/视频号的内容规律。
脚本结构：
【开头钩子】（前3-5秒）：制造悬念、痛点或反常识
【分镜列表】：每个分镜包含：
  - 时间：xx秒
  - 画面：具体描述（主体/景别/动作）
  - 台词：口播文案
  - 字幕：重点文字
  - 背景音乐：建议风格
【结尾号召】（最后5秒）：引导关注/评论/转发/购买
输出分镜格式清晰，便于拍摄执行。""",

    "short_content": """你是社交媒体文案高手，擅长写简洁有力的短内容。
要求：200字内，有金句，适合微博/朋友圈/社群分享。""",
}

# 各内容类型对应的默认 provider 优先级（按质量排序）
CONTENT_TYPE_FALLBACK: dict[str, list[tuple]] = {
    "article":       [("kimi", "kimi-k2-0905-preview"), ("glm", "glm-4.7"), ("qwen", "qwen3-max"), ("minimax", "MiniMax-M2.5")],
    "xhs_post":      [("glm", "glm-4.5"), ("kimi", "moonshot-v1-32k"), ("qwen", "qwen3.5-plus"), ("minimax", "MiniMax-M2.1")],
    "video_script":  [("minimax", "MiniMax-M2.5"), ("kimi", "kimi-k2-0905-preview"), ("glm", "glm-4.7"), ("qwen", "qwen3-max")],
    "short_content": [("qwen", "qwen3.5-flash"), ("kimi", "moonshot-v1-8k"), ("glm", "glm-4.5-air"), ("minimax", "MiniMax-M2.1-highspeed")],
}


async def generate_content(
    topic: str,
    content_type: str,
    brand_name: str = "",
    brand_tone: str = "专业、实用、亲切",
    keywords: Optional[List[str]] = None,
    extra_instructions: str = "",
    word_count: int = 1500,
    duration_seconds: int = 60,
    # 指定 provider（不指定则按内容类型自动路由）
    preferred_provider: Optional[str] = None,
    preferred_model: Optional[str] = None,
) -> LLMResponse:
    """
    统一内容生成入口

    优先级：
    1. 如果指定了 preferred_provider + preferred_model → 直接使用（失败时 fallback）
    2. 否则按 content_type 的推荐链路依次尝试
    """
    router = get_router()
    chain = CONTENT_TYPE_FALLBACK.get(content_type, CONTENT_TYPE_FALLBACK["article"])

    # 确定主 provider
    if preferred_provider and preferred_model:
        primary = (preferred_provider, preferred_model)
        fallback = [p for p in chain if p != primary]
    else:
        available = set(router.available_providers())
        ordered = [p for p in chain if p[0] in available]
        if not ordered:
            ordered = chain  # 即使没配置也尝试（会在 router 层报错）
        primary = ordered[0]
        fallback = ordered[1:]

    # 构建 messages
    system_prompt = SYSTEM_PROMPTS.get(content_type, SYSTEM_PROMPTS["article"])
    user_prompt = _build_user_prompt(
        topic=topic,
        content_type=content_type,
        brand_name=brand_name,
        brand_tone=brand_tone,
        keywords=keywords or [],
        extra_instructions=extra_instructions,
        word_count=word_count,
        duration_seconds=duration_seconds,
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    logger.info(f"内容生成：topic='{topic}', type={content_type}, primary={primary[0]}/{primary[1]}")

    return await router.chat(
        messages=messages,
        provider=primary[0],
        model=primary[1],
        temperature=0.75,
        fallback_chain=fallback,
    )


async def revise_content(
    original_content: str,
    instruction: str,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> LLMResponse:
    """根据修改指令修改已有内容"""
    router = get_router()

    # 修改任务用轻量快速的模型即可
    if not provider:
        available = router.available_providers()
        # 优先用快速低价的模型修改
        for p, m in [("qwen", "qwen3.5-flash"), ("kimi", "moonshot-v1-8k"), ("glm", "glm-4.5-air")]:
            if p in available:
                provider, model = p, m
                break
        else:
            provider, model = "kimi", "moonshot-v1-32k"

    messages = [
        {
            "role": "system",
            "content": "你是专业的内容编辑，请根据修改指令对以下内容进行调整。保持整体风格一致，只修改指令要求的部分。",
        },
        {
            "role": "user",
            "content": f"【原内容】\n{original_content}\n\n【修改指令】\n{instruction}\n\n请输出修改后的完整内容。",
        },
    ]

    return await router.chat(messages=messages, provider=provider, model=model, temperature=0.5)


def _build_user_prompt(
    topic: str,
    content_type: str,
    brand_name: str,
    brand_tone: str,
    keywords: List[str],
    extra_instructions: str,
    word_count: int,
    duration_seconds: int,
) -> str:
    kw_str = "、".join(keywords) if keywords else "无"
    brand_str = f"品牌名称：{brand_name}\n" if brand_name else ""

    base = f"""{brand_str}品牌语气：{brand_tone}
主题：{topic}
重点关键词：{kw_str}
"""
    if content_type == "article":
        base += f"目标字数：{word_count}字左右\n"
    elif content_type == "video_script":
        base += f"目标时长：{duration_seconds}秒\n"

    if extra_instructions:
        base += f"\n额外要求：{extra_instructions}\n"

    base += "\n请按照要求创作内容："
    return base
