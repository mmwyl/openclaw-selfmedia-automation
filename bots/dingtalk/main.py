"""
钉钉 Bot 独立服务
接收钉钉机器人消息回调，转发到 Gateway 处理
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://gateway:8000")
APP_SECRET  = os.getenv("DINGTALK_APP_SECRET", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = httpx.AsyncClient(base_url=GATEWAY_URL, timeout=30.0)
    logger.info(f"钉钉 Bot 启动，Gateway: {GATEWAY_URL}")
    yield
    await app.state.client.aclose()


app = FastAPI(title="钉钉 Bot", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "dingtalk-bot"}


@app.post("/webhook/dingtalk")
async def dingtalk_event(request: Request):
    """接收钉钉机器人消息"""
    # 签名验证
    timestamp = request.headers.get("timestamp", "")
    sign      = request.headers.get("sign", "")

    if APP_SECRET:
        if not _verify_sign(timestamp, sign):
            raise HTTPException(status_code=401, detail="签名验证失败")

    body = await request.json()
    msg_type = body.get("msgtype", "")

    if msg_type != "text":
        # 只处理文本消息
        return _dingtalk_text("暂时只支持文本消息，请直接输入指令")

    text = body.get("text", {}).get("content", "").strip()
    # 钉钉消息可能带 @机器人 前缀，去掉
    import re
    text = re.sub(r"@\S+\s*", "", text).strip()

    if not text:
        return _dingtalk_text("请输入指令，回复「帮助」查看所有功能")

    # 转发到 Gateway
    try:
        resp = await request.app.state.client.post(
            "/api/v1/webhooks/dingtalk", json=body
        )
        resp.raise_for_status()
        result = resp.json()
        # Gateway 返回的文本内容
        reply_text = result.get("reply", "已收到，处理中...")
    except Exception as e:
        logger.error(f"转发到 Gateway 失败: {e}")
        reply_text = "⚠️ 服务暂时异常，请稍后重试"

    return _dingtalk_text(reply_text)


def _verify_sign(timestamp: str, sign: str) -> bool:
    """验证钉钉消息签名"""
    try:
        string_to_sign = f"{timestamp}\n{APP_SECRET}"
        hmac_code = hmac.new(
            APP_SECRET.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        expected = base64.b64encode(hmac_code).decode("utf-8")
        return expected == sign
    except Exception:
        return False


def _dingtalk_text(content: str) -> dict:
    return {"msgtype": "markdown", "markdown": {"title": "运营助手", "text": content}}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8101)
