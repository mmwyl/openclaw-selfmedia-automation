"""
快速验证脚本：测试所有已配置的大模型是否可正常调用
在服务器上执行：python test_llm_providers.py

需要先安装：pip install openai tenacity
"""
import asyncio
import os
import sys

# ── 模拟加载 .env（简化版，不依赖 dotenv）─────────────────
def load_env(path=".env"):
    if not os.path.exists(path):
        print(f"[WARN] {path} 不存在，从系统环境变量读取")
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


load_env()

from openai import AsyncOpenAI
import httpx

# ── 所有 provider 配置 ──────────────────────────────────
PROVIDERS = {
    "kimi": {
        "base_url": "https://api.moonshot.cn/v1",
        "api_key_env": "MOONSHOT_API_KEY",
        "model": "moonshot-v1-8k",
        "display": "Kimi (月之暗面)",
    },
    "glm": {
        "base_url": "https://api.z.ai/api/paas/v4/",
        "api_key_env": "ZAI_API_KEY",
        "model": "glm-4.5-air",
        "display": "智谱 GLM (Z.AI)",
    },
    "minimax": {
        "base_url": "https://api.minimax.io/v1",
        "api_key_env": "MINIMAX_API_KEY",
        "model": "MiniMax-M2.1-highspeed",
        "display": "MiniMax",
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "DASHSCOPE_API_KEY",
        "model": "qwen3.5-flash",
        "display": "通义千问 (阿里云)",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4o-mini",
        "display": "OpenAI",
    },
}

TEST_PROMPT = "你好，请用一句话介绍你自己（模型名称+主要特点）"


async def test_provider(name: str, cfg: dict) -> dict:
    api_key = os.getenv(cfg["api_key_env"], "")
    if not api_key:
        return {"status": "skipped", "reason": f"未配置 {cfg['api_key_env']}"}

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=cfg["base_url"],
        timeout=httpx.Timeout(30.0),
    )
    try:
        resp = await client.chat.completions.create(
            model=cfg["model"],
            messages=[{"role": "user", "content": TEST_PROMPT}],
            max_tokens=100,
            temperature=0.7,
        )
        content = resp.choices[0].message.content or ""
        tokens = resp.usage.total_tokens if resp.usage else "?"
        return {"status": "ok", "response": content[:100], "tokens": tokens}
    except Exception as e:
        return {"status": "error", "error": str(e)}
    finally:
        await client.close()


async def main():
    print("\n" + "═" * 60)
    print("  大模型 API 连通性测试")
    print("═" * 60)

    tasks = {name: test_provider(name, cfg) for name, cfg in PROVIDERS.items()}
    results = {}
    for name, task in tasks.items():
        results[name] = await task

    ok_count = skipped_count = error_count = 0
    for name, cfg in PROVIDERS.items():
        r = results[name]
        icon = {"ok": "✅", "skipped": "⏭️ ", "error": "❌"}.get(r["status"], "?")
        print(f"\n{icon} {cfg['display']} ({name})")
        if r["status"] == "ok":
            ok_count += 1
            print(f"   模型: {cfg['model']}")
            print(f"   回复: {r['response']}")
            print(f"   Tokens: {r['tokens']}")
        elif r["status"] == "skipped":
            skipped_count += 1
            print(f"   {r['reason']}")
        else:
            error_count += 1
            print(f"   错误: {r['error']}")

    print("\n" + "─" * 60)
    print(f"结果汇总：✅ {ok_count} 可用 | ⏭️  {skipped_count} 未配置 | ❌ {error_count} 失败")
    if ok_count == 0:
        print("\n⚠️  没有可用的 LLM provider，请在 .env 中配置至少一个 API Key")
        sys.exit(1)
    print("═" * 60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
