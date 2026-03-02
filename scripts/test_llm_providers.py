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
        "api_key_env": "sk-nQCbhNg2e9S5Qga9acB7DIZmQUZCMsUoUdtENgAVR2l94hJs",
        "model": "moonshot-v1-8k",
        "display": "Kimi (月之暗面)",
    },
    "glm": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key_env": "e425b0a38b054f0abc3af72211c41302.YZDiDaTb302QvpEl",
        "model": "glm-4.5-air",
        "display": "智谱 GLM (Z.AI)",
    },
    "minimax": {
        "base_url": "https://api.minimaxi.com/v1",
        "api_key_env": "sk-cp-XXLjSelvmbSRMXOTxBoF_IFZfGPJIChjyaqtwpsMavEGbWAScdnAxmmGBzYxoW98TeCi4cHPdfiU7SFt_XR1EtEmBvg0IWbW4dE_T6eHHbzU1TE4ia18HHA",
        "model": "MiniMax-M2.5",
        "display": "MiniMax",
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "sk-23c3932dfa9a4822a7cc8ee078149d30",
        "model": "qwen3.5-flash",
        "display": "通义千问 (阿里云)",
    }
}

TEST_PROMPT = "你好，请用一句话介绍你自己（模型名称+主要特点）"


async def test_provider(name: str, cfg: dict) -> dict:
    # 优先从环境变量读取，如果失败且 api_key_env 本身看起来像 key，则直接使用
    api_key = os.getenv(cfg["api_key_env"])
    if not api_key:
        # 简单判断是否为 API Key 格式（sk- 开头或包含点号/下划线的长字符串）
        if cfg["api_key_env"].startswith("sk-") or len(cfg["api_key_env"]) > 20:
            api_key = cfg["api_key_env"]

    if not api_key:
        return {"status": "skipped", "reason": f"未配置环境变量 {cfg['api_key_env']}"}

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
        import traceback
        return {"status": "error", "error": f"{type(e).__name__}: {str(e)}"}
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
